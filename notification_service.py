"""
Telegram Notification Service for POS System

This standalone service monitors the POS inventory database and sends
Telegram notifications for:
  1. Zero-stock products (real-time polling every 5 minutes)
  2. Daily sales reports (top selling products from previous day)

Author: Claude Code
License: MIT
"""

import json
import logging
import os
import signal
import sqlite3
import sys
import threading
import time
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler

import requests
import pytz


class StateTracker:
    """Manage notification state to prevent duplicate alerts"""

    def __init__(self, config):
        self.db_path = config['database']['state_db_path']
        self.logger = logging.getLogger('StateTracker')
        self.init_database()

    def init_database(self):
        """Initialize state tracking database with required schema"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Table: Track which products have been notified as out-of-stock
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS notified_products (
                    product_id INTEGER PRIMARY KEY,
                    barcode TEXT NOT NULL,
                    product_name TEXT NOT NULL,
                    notified_at TEXT NOT NULL
                )
            ''')

            # Table: Track when daily reports were sent
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS daily_report_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_date TEXT NOT NULL,
                    sent_at TEXT NOT NULL,
                    top_products_count INTEGER,
                    total_sales REAL
                )
            ''')

            # Table: Service metadata and state
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS service_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            ''')

            conn.commit()
            conn.close()
            self.logger.info("State database initialized successfully")
        except sqlite3.Error as e:
            self.logger.error(f"Failed to initialize state database: {e}")
            raise

    def is_notified(self, product_id):
        """Check if product has already been notified as out of stock"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute(
                'SELECT 1 FROM notified_products WHERE product_id = ?',
                (product_id,)
            )
            result = cursor.fetchone()
            conn.close()
            return result is not None
        except sqlite3.Error as e:
            self.logger.error(f"Error checking notification status: {e}")
            return False

    def mark_notified(self, product):
        """Mark product as notified for out-of-stock"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO notified_products
                (product_id, barcode, product_name, notified_at)
                VALUES (?, ?, ?, ?)
            ''', (
                product['id'],
                product['barcode'],
                product['name'],
                datetime.now().isoformat()
            ))
            conn.commit()
            conn.close()
            self.logger.debug(f"Marked product {product['id']} as notified")
        except sqlite3.Error as e:
            self.logger.error(f"Error marking product as notified: {e}")

    def cleanup_restocked_products(self, all_products):
        """Remove products from notification list if they're back in stock"""
        in_stock_ids = [p['id'] for p in all_products if p.get('quantity', 0) > 0]

        if not in_stock_ids:
            return 0

        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            placeholders = ','.join('?' * len(in_stock_ids))
            cursor.execute(
                f'DELETE FROM notified_products WHERE product_id IN ({placeholders})',
                in_stock_ids
            )

            deleted_count = cursor.rowcount
            conn.commit()
            conn.close()

            if deleted_count > 0:
                self.logger.info(f"Cleaned up {deleted_count} restocked products from notification list")

            return deleted_count
        except sqlite3.Error as e:
            self.logger.error(f"Error cleaning up restocked products: {e}")
            return 0

    def report_sent_today(self):
        """Check if daily report was already sent today"""
        today = datetime.now().date().isoformat()

        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute(
                'SELECT 1 FROM daily_report_log WHERE report_date = ?',
                (today,)
            )
            result = cursor.fetchone()
            conn.close()
            return result is not None
        except sqlite3.Error as e:
            self.logger.error(f"Error checking daily report status: {e}")
            return False

    def log_daily_report(self, date, product_count, total_sales):
        """Log that daily report was sent"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO daily_report_log
                (report_date, sent_at, top_products_count, total_sales)
                VALUES (?, ?, ?, ?)
            ''', (
                date.isoformat(),
                datetime.now().isoformat(),
                product_count,
                total_sales
            ))
            conn.commit()
            conn.close()
            self.logger.info(f"Logged daily report for {date}")
        except sqlite3.Error as e:
            self.logger.error(f"Error logging daily report: {e}")


class POSDatabaseReader:
    """Read-only access to POS inventory database"""

    def __init__(self, config):
        self.db_path = config['database']['pos_db_path']
        self.logger = logging.getLogger('POSDatabaseReader')
        self.timeout = 5.0  # 5 second timeout to avoid locking GUI app

    def _connect(self):
        """Create a database connection with timeout"""
        return sqlite3.connect(self.db_path, timeout=self.timeout)

    def get_zero_stock_products(self):
        """Get all products with quantity = 0"""
        try:
            conn = self._connect()
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            cursor.execute('''
                SELECT id, barcode, name, category, brand, quantity
                FROM products
                WHERE quantity = 0
                ORDER BY name
            ''')

            products = [dict(row) for row in cursor.fetchall()]
            conn.close()

            self.logger.debug(f"Found {len(products)} zero-stock products")
            return products
        except sqlite3.Error as e:
            self.logger.error(f"Error querying zero-stock products: {e}")
            return []

    def get_all_products(self):
        """Get all products (for restocking cleanup)"""
        try:
            conn = self._connect()
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            cursor.execute('SELECT id, quantity FROM products')

            products = [dict(row) for row in cursor.fetchall()]
            conn.close()

            return products
        except sqlite3.Error as e:
            self.logger.error(f"Error querying all products: {e}")
            return []

    def get_top_selling_products(self, date, limit=10, metric='quantity'):
        """
        Get top selling products for a specific date.

        Args:
            date: Date to query (datetime.date object)
            limit: Number of top products to return
            metric: 'quantity' (units sold) or 'revenue' (total sales amount)

        Returns:
            List of product dictionaries with sales statistics
        """
        try:
            conn = self._connect()
            cursor = conn.cursor()

            # Sales are timestamped, filter by date
            date_start = f"{date} 00:00:00"
            date_end = f"{date} 23:59:59"

            if metric == 'quantity':
                order_by = 'total_quantity DESC'
            else:  # revenue
                order_by = 'total_revenue DESC'

            query = f'''
                SELECT
                    p.id,
                    p.name,
                    p.barcode,
                    p.category,
                    p.brand,
                    SUM(s.quantity) as total_quantity,
                    SUM(s.total) as total_revenue,
                    COUNT(DISTINCT s.folio) as transaction_count
                FROM sales s
                JOIN products p ON s.product_id = p.id
                WHERE s.timestamp BETWEEN ? AND ?
                GROUP BY p.id
                ORDER BY {order_by}
                LIMIT ?
            '''

            cursor.execute(query, (date_start, date_end, limit))

            columns = [desc[0] for desc in cursor.description]
            products = [dict(zip(columns, row)) for row in cursor.fetchall()]

            conn.close()

            self.logger.debug(f"Found {len(products)} top selling products for {date}")
            return products
        except sqlite3.Error as e:
            self.logger.error(f"Error querying top selling products: {e}")
            return []

    def get_total_sales(self, date):
        """Get total sales statistics for a specific date"""
        try:
            conn = self._connect()
            cursor = conn.cursor()

            date_start = f"{date} 00:00:00"
            date_end = f"{date} 23:59:59"

            cursor.execute('''
                SELECT
                    COALESCE(SUM(total), 0) as total_sales,
                    COUNT(DISTINCT folio) as total_transactions,
                    COUNT(DISTINCT product_id) as unique_products
                FROM sales
                WHERE timestamp BETWEEN ? AND ?
            ''', (date_start, date_end))

            result = cursor.fetchone()
            conn.close()

            return {
                'total_sales': result[0],
                'total_transactions': result[1],
                'unique_products': result[2]
            }
        except sqlite3.Error as e:
            self.logger.error(f"Error querying total sales: {e}")
            return {
                'total_sales': 0.0,
                'total_transactions': 0,
                'unique_products': 0
            }


class TelegramNotifier:
    """Handle all Telegram communications"""

    def __init__(self, config):
        self.bot_token = config['telegram']['bot_token']
        self.chat_id = config['telegram']['chat_id']
        self.templates = config['notifications']
        self.base_url = f"https://api.telegram.org/bot{self.bot_token}"
        self.logger = logging.getLogger('TelegramNotifier')
        self.max_retries = 3
        self.retry_delay = 2  # seconds

    def send_message(self, text, parse_mode='Markdown'):
        """Send a message via Telegram with retry logic"""
        url = f"{self.base_url}/sendMessage"
        data = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": parse_mode
        }

        for attempt in range(self.max_retries):
            try:
                response = requests.post(url, json=data, timeout=10)
                response.raise_for_status()
                result = response.json()

                if result.get('ok'):
                    self.logger.debug(f"Message sent successfully (attempt {attempt + 1})")
                    return result
                else:
                    self.logger.warning(f"Telegram API returned error: {result.get('description')}")
                    return None

            except requests.RequestException as e:
                self.logger.error(f"Network error sending message (attempt {attempt + 1}/{self.max_retries}): {e}")

                if attempt < self.max_retries - 1:
                    sleep_time = self.retry_delay * (2 ** attempt)  # Exponential backoff
                    self.logger.info(f"Retrying in {sleep_time} seconds...")
                    time.sleep(sleep_time)
                else:
                    self.logger.error("Max retries reached, giving up")
                    return None

        return None

    def send_out_of_stock_alert(self, product):
        """Send zero-stock alert notification"""
        if not self.templates['out_of_stock']['enabled']:
            self.logger.debug("Out-of-stock alerts are disabled in configuration")
            return None

        template = self.templates['out_of_stock']['message_template']
        message = template.format(
            name=product.get('name', 'N/A'),
            barcode=product.get('barcode', 'N/A'),
            category=product.get('category', 'N/A'),
            brand=product.get('brand', 'N/A'),
            timestamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        )

        self.logger.info(f"Sending out-of-stock alert for product: {product.get('name')}")
        return self.send_message(message)

    def send_daily_report(self, date, top_products, total_sales):
        """Send daily sales report notification"""
        if not self.templates['daily_report']['enabled']:
            self.logger.debug("Daily reports are disabled in configuration")
            return None

        # Handle case where no sales were made
        if not top_products or total_sales['total_sales'] == 0:
            message = f"📊 REPORTE DIARIO - {date.strftime('%Y-%m-%d')}\n\n"
            message += "ℹ️ No hay ventas registradas para esta fecha."
            self.logger.info(f"Sending daily report for {date} (no sales)")
            return self.send_message(message)

        # Format product list
        products_text = ""
        for i, product in enumerate(top_products, 1):
            products_text += (
                f"{i}. *{product['name']}*\n"
                f"   • Unidades: {product['total_quantity']}\n"
                f"   • Ingresos: ${product['total_revenue']:.2f}\n"
                f"   • Transacciones: {product['transaction_count']}\n\n"
            )

        template = self.templates['daily_report']['message_template']
        message = template.format(
            date=date.strftime('%Y-%m-%d'),
            count=len(top_products),
            products=products_text.strip(),
            total=total_sales['total_sales'],
            unique_count=total_sales['unique_products']
        )

        self.logger.info(f"Sending daily report for {date} with {len(top_products)} products")
        return self.send_message(message)


class NotificationService:
    """Main service orchestrator for notification system"""

    def __init__(self, config_path='config.json'):
        self.config = self._load_config(config_path)
        self.logger = self._setup_logging()
        self.running = False
        self.threads = []

        # Initialize components
        self.telegram = TelegramNotifier(self.config)
        self.state_tracker = StateTracker(self.config)
        self.pos_db = POSDatabaseReader(self.config)

        self.logger.info("Notification service initialized")

    def _load_config(self, config_path):
        """Load configuration from JSON file"""
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            print(f"Error: Configuration file '{config_path}' not found!")
            print("Please copy config.example.json to config.json and configure your settings.")
            sys.exit(1)
        except json.JSONDecodeError as e:
            print(f"Error: Invalid JSON in configuration file: {e}")
            sys.exit(1)

    def _setup_logging(self):
        """Configure logging system"""
        log_config = self.config['logging']

        # Create logs directory if it doesn't exist
        os.makedirs('logs', exist_ok=True)

        # Create main logger
        logger = logging.getLogger('NotificationService')
        logger.setLevel(getattr(logging, log_config['log_level']))

        # Console handler
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        console_formatter = logging.Formatter(
            '%(asctime)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        console_handler.setFormatter(console_formatter)

        # Main file handler (rotating)
        file_handler = RotatingFileHandler(
            log_config['log_file'],
            maxBytes=log_config['max_bytes'],
            backupCount=log_config['backup_count']
        )
        file_handler.setLevel(logging.DEBUG)
        file_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s'
        )
        file_handler.setFormatter(file_formatter)

        # Error file handler
        error_handler = RotatingFileHandler(
            log_config['error_log_file'],
            maxBytes=log_config['max_bytes'],
            backupCount=log_config['backup_count']
        )
        error_handler.setLevel(logging.ERROR)
        error_handler.setFormatter(file_formatter)

        # Add handlers
        logger.addHandler(console_handler)
        logger.addHandler(file_handler)
        logger.addHandler(error_handler)

        return logger

    def zero_stock_monitor(self):
        """Monitor and alert for zero-stock products"""
        interval = self.config['polling']['zero_stock_interval_seconds']
        self.logger.info(f"Zero-stock monitor started (polling every {interval}s)")

        while self.running:
            try:
                # Get all zero-stock products
                zero_stock_products = self.pos_db.get_zero_stock_products()

                # Send alerts for new zero-stock products
                for product in zero_stock_products:
                    if not self.state_tracker.is_notified(product['id']):
                        self.telegram.send_out_of_stock_alert(product)
                        self.state_tracker.mark_notified(product)

                # Cleanup: Remove products that are back in stock
                all_products = self.pos_db.get_all_products()
                self.state_tracker.cleanup_restocked_products(all_products)

            except Exception as e:
                self.logger.error(f"Error in zero_stock_monitor: {e}", exc_info=True)

            # Sleep for the configured interval
            time.sleep(interval)

    def daily_report_scheduler(self):
        """Schedule and send daily sales reports"""
        send_time = self.config['daily_report']['send_time']
        timezone_str = self.config['daily_report']['timezone']
        timezone = pytz.timezone(timezone_str)

        self.logger.info(f"Daily report scheduler started (send time: {send_time} {timezone_str})")

        while self.running:
            try:
                now = datetime.now(timezone)
                target_hour, target_minute = map(int, send_time.split(':'))

                # Check if it's time to send the report
                if now.hour == target_hour and now.minute == target_minute:
                    if not self.state_tracker.report_sent_today():
                        self._send_daily_report()
                        # Sleep for 60 seconds to avoid re-triggering
                        time.sleep(60)

            except Exception as e:
                self.logger.error(f"Error in daily_report_scheduler: {e}", exc_info=True)

            # Check every 30 seconds
            time.sleep(30)

    def _send_daily_report(self):
        """Generate and send the daily sales report"""
        yesterday = (datetime.now() - timedelta(days=1)).date()

        self.logger.info(f"Generating daily report for {yesterday}")

        # Get top selling products
        top_products = self.pos_db.get_top_selling_products(
            date=yesterday,
            limit=self.config['daily_report']['top_products_count'],
            metric=self.config['daily_report']['metric']
        )

        # Get total sales statistics
        total_sales = self.pos_db.get_total_sales(yesterday)

        # Send the report
        self.telegram.send_daily_report(yesterday, top_products, total_sales)

        # Log that report was sent
        self.state_tracker.log_daily_report(
            yesterday,
            len(top_products),
            total_sales['total_sales']
        )

    def health_monitor(self):
        """Periodic health check and logging"""
        interval = self.config['polling']['health_check_interval_seconds']
        self.logger.info(f"Health monitor started (checking every {interval}s)")

        while self.running:
            try:
                # Simple health check - log that service is running
                self.logger.debug("Service health check: OK")

                # Could add additional checks here:
                # - Database connectivity
                # - Telegram API connectivity
                # - Thread status

            except Exception as e:
                self.logger.error(f"Error in health_monitor: {e}", exc_info=True)

            time.sleep(interval)

    def start(self):
        """Start the notification service"""
        self.logger.info("=" * 60)
        self.logger.info("Starting Telegram Notification Service")
        self.logger.info("=" * 60)

        self.running = True

        # Start monitoring threads
        self.threads = [
            threading.Thread(target=self.zero_stock_monitor, daemon=True, name="ZeroStockMonitor"),
            threading.Thread(target=self.daily_report_scheduler, daemon=True, name="DailyReportScheduler"),
            threading.Thread(target=self.health_monitor, daemon=True, name="HealthMonitor")
        ]

        for thread in self.threads:
            thread.start()
            self.logger.info(f"Started thread: {thread.name}")

        # Setup signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

        self.logger.info("Service started successfully. Press Ctrl+C to stop.")
        print("\n✅ Notification service is running. Press Ctrl+C to stop.\n")

        # Keep main thread alive
        try:
            while self.running:
                time.sleep(1)
        except KeyboardInterrupt:
            self._shutdown()

    def _signal_handler(self, signum, frame):
        """Handle shutdown signals"""
        self.logger.info(f"Received signal {signum}, initiating shutdown...")
        self._shutdown()

    def _shutdown(self):
        """Gracefully shutdown the service"""
        if not self.running:
            return

        self.logger.info("Shutting down notification service...")
        self.running = False

        # Wait for threads to finish (with timeout)
        for thread in self.threads:
            if thread.is_alive():
                self.logger.debug(f"Waiting for thread {thread.name} to finish...")
                thread.join(timeout=5)

        self.logger.info("Service shutdown complete")
        print("\n✅ Service stopped cleanly.\n")
        sys.exit(0)


def main():
    """Main entry point for the notification service"""
    print("=" * 60)
    print("  Telegram Notification Service for POS System")
    print("=" * 60)
    print()

    try:
        service = NotificationService()
        service.start()
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        logging.error(f"Fatal error starting service: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
