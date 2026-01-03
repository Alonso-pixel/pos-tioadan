#TODO: Role-based access control to database
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
from datetime import datetime
from fpdf import FPDF
from openpyxl import load_workbook
import os
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

def round_price(value):
    """Round monetary values to 1 decimal place using standard rounding (round half up)"""
    try:
        # Use Decimal for precise rounding to avoid banker's rounding
        decimal_value = Decimal(str(float(value)))
        return float(decimal_value.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))
    except (ValueError, TypeError, InvalidOperation):
        return 0.0

# Database Module
class Database:
    def __init__(self, db_name="pos_inventory.db"):
        self.db_name = db_name
        self.init_database()
    
    def init_database(self):
        """Initialize database tables"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()

        # Products table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                barcode TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                price REAL NOT NULL,
                quantity INTEGER NOT NULL,
                category TEXT,
                brand TEXT
            )
        ''')

        # Sales table - check if folio column exists
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                folio TEXT,
                product_id INTEGER,
                quantity INTEGER,
                total REAL,
                timestamp TEXT,
                FOREIGN KEY (product_id) REFERENCES products(id)
            )
        ''')

        # Add folio column if it doesn't exist (for existing databases)
        try:
            cursor.execute('ALTER TABLE sales ADD COLUMN folio TEXT')
            conn.commit()
        except sqlite3.OperationalError:
            pass  # Column already exists

        # Add cost column if it doesn't exist (for existing databases)
        try:
            cursor.execute('ALTER TABLE products ADD COLUMN cost REAL DEFAULT 0')
            conn.commit()
        except sqlite3.OperationalError:
            pass  # Column already exists

        # Add brand column if it doesn't exist (for existing databases)
        try:
            cursor.execute('ALTER TABLE products ADD COLUMN brand TEXT DEFAULT "General"')
            conn.commit()
        except sqlite3.OperationalError:
            pass  # Column already exists

        # Add product_barcode column if it doesn't exist (for existing databases)
        try:
            cursor.execute('ALTER TABLE products ADD COLUMN product_barcode TEXT DEFAULT ""')
            conn.commit()
        except sqlite3.OperationalError:
            pass  # Column already exists

        # Folio counter table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS folio_counter (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                current_folio INTEGER NOT NULL DEFAULT 0
            )
        ''')

        # Initialize folio counter if not exists
        cursor.execute('SELECT COUNT(*) FROM folio_counter WHERE id = 1')
        if cursor.fetchone()[0] == 0:
            cursor.execute('INSERT INTO folio_counter (id, current_folio) VALUES (1, 0)')

        conn.commit()
        conn.close()

        # Run one-time price rounding migration
        self.migrate_prices_to_one_decimal()

    def migrate_prices_to_one_decimal(self):
        """One-time migration: Round all prices and costs to 1 decimal place"""
        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()

            # Check if migration already ran
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS migrations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    applied_at TEXT NOT NULL
                )
            ''')

            cursor.execute('SELECT COUNT(*) FROM migrations WHERE name = ?',
                          ('round_prices_to_one_decimal',))
            if cursor.fetchone()[0] > 0:
                conn.close()
                return  # Migration already applied

            # Perform migration: Round price and cost to 1 decimal
            cursor.execute('''
                UPDATE products
                SET price = ROUND(price, 1),
                    cost = ROUND(cost, 1)
            ''')

            # Record migration
            cursor.execute('''
                INSERT INTO migrations (name, applied_at)
                VALUES (?, ?)
            ''', ('round_prices_to_one_decimal', datetime.now().isoformat()))

            conn.commit()
            conn.close()

        except Exception as e:
            print(f"Migration error: {e}")
            if 'conn' in locals():
                conn.close()

    def add_product(self, barcode, name, price, quantity, category="General", cost=0, brand="General", product_barcode=""):
        """Add a new product to inventory"""
        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO products (barcode, name, price, quantity, category, cost, brand, product_barcode)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (barcode, name, round_price(price), quantity, category, round_price(cost), brand, product_barcode))
            conn.commit()
            conn.close()
            return True
        except sqlite3.IntegrityError:
            return False
    
    def get_product_by_barcode(self, barcode):
        """Retrieve product by Clave (internal code) with columns in correct order"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        # Explicitly specify column order
        cursor.execute('''
            SELECT id, barcode, product_barcode, name, cost, price, quantity, category, brand
            FROM products
            WHERE barcode = ?
        ''', (barcode,))
        product = cursor.fetchone()
        conn.close()
        return product

    def get_product_by_product_barcode(self, product_barcode):
        """Retrieve product by Código de barras (actual product barcode) with columns in correct order"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        # Explicitly specify column order
        cursor.execute('''
            SELECT id, barcode, product_barcode, name, cost, price, quantity, category, brand
            FROM products
            WHERE product_barcode = ? AND product_barcode != ""
        ''', (product_barcode,))
        product = cursor.fetchone()
        conn.close()
        return product

    def search_products_by_clave_partial(self, search_term):
        """Search products where Clave (barcode) contains the search term (case-insensitive)"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        # Use LIKE with COLLATE NOCASE for case-insensitive partial matching
        cursor.execute('''
            SELECT id, barcode, product_barcode, name, cost, price, quantity, category, brand
            FROM products
            WHERE barcode LIKE ? COLLATE NOCASE
            ORDER BY barcode
        ''', (f'%{search_term}%',))
        products = cursor.fetchall()
        conn.close()
        return products

    def search_products_by_barcode_partial(self, search_term):
        """Search products where Código de barras contains the search term (case-insensitive)"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        # Use LIKE with COLLATE NOCASE for case-insensitive partial matching, excluding empty barcodes
        cursor.execute('''
            SELECT id, barcode, product_barcode, name, cost, price, quantity, category, brand
            FROM products
            WHERE product_barcode LIKE ? COLLATE NOCASE AND product_barcode != ""
            ORDER BY product_barcode
        ''', (f'%{search_term}%',))
        products = cursor.fetchall()
        conn.close()
        return products

    def get_all_products(self):
        """Get all products with columns in correct display order"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        # Explicitly specify column order to match TreeView display
        cursor.execute('''
            SELECT id, barcode, product_barcode, name, cost, price, quantity, category, brand
            FROM products
            ORDER BY name
        ''')
        products = cursor.fetchall()
        conn.close()
        return products
    
    def update_quantity(self, product_id, new_quantity):
        """Update product quantity"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('UPDATE products SET quantity = ? WHERE id = ?',
                      (new_quantity, product_id))
        conn.commit()
        conn.close()

    def update_product(self, product_id, barcode, name, price, quantity, category, cost=0, brand="General", product_barcode=""):
        """Update all product fields"""
        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE products
                SET barcode = ?, name = ?, price = ?, quantity = ?, category = ?, cost = ?, brand = ?, product_barcode = ?
                WHERE id = ?
            ''', (barcode, name, round_price(price), quantity, category, round_price(cost), brand, product_barcode, product_id))
            affected_rows = cursor.rowcount
            conn.commit()
            conn.close()
            return affected_rows > 0
        except sqlite3.IntegrityError:
            return False  # Barcode already exists
        except Exception as e:
            return False
    
    def get_next_folio(self):
        """Get and increment the next folio number"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()

        # Get current folio
        cursor.execute('SELECT current_folio FROM folio_counter WHERE id = 1')
        current_folio = cursor.fetchone()[0]

        # Increment folio
        next_folio = current_folio + 1
        cursor.execute('UPDATE folio_counter SET current_folio = ? WHERE id = 1', (next_folio,))

        conn.commit()
        conn.close()

        # Return formatted folio (e.g., F-0001)
        return f"F-{next_folio:04d}"

    def record_sale(self, folio, product_id, quantity, total):
        """Record a sale transaction with folio"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute('''
            INSERT INTO sales (folio, product_id, quantity, total, timestamp)
            VALUES (?, ?, ?, ?, ?)
        ''', (folio, product_id, quantity, total, timestamp))
        conn.commit()
        conn.close()

    def increment_product_quantity(self, barcode, increment=1):
        """Increment product quantity by barcode"""
        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE products
                SET quantity = quantity + ?
                WHERE barcode = ?
            ''', (increment, barcode))
            affected_rows = cursor.rowcount
            conn.commit()
            conn.close()
            return affected_rows > 0
        except Exception as e:
            return False

    def delete_product(self, product_id):
        """Delete a product from inventory"""
        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            cursor.execute('DELETE FROM products WHERE id = ?', (product_id,))
            affected_rows = cursor.rowcount
            conn.commit()
            conn.close()
            return affected_rows > 0
        except Exception as e:
            return False

    def get_all_categories(self):
        """Get all distinct categories from products"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('SELECT DISTINCT category FROM products WHERE category IS NOT NULL ORDER BY category')
        categories = [row[0] for row in cursor.fetchall()]
        conn.close()
        return categories

    def get_all_brands(self):
        """Get all distinct brands from products"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('SELECT DISTINCT brand FROM products WHERE brand IS NOT NULL ORDER BY brand')
        brands = [row[0] for row in cursor.fetchall()]
        conn.close()
        return brands

    def get_brands_by_category(self, category):
        """Get all distinct brands for a specific category"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT DISTINCT brand
            FROM products
            WHERE category = ? AND brand IS NOT NULL
            ORDER BY brand
        ''', (category,))
        brands = [row[0] for row in cursor.fetchall()]
        conn.close()
        return brands

    def get_products_by_filters(self, category=None, brand=None, out_of_stock=False):
        """Get products filtered by category, brand, and/or out-of-stock status"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()

        query = '''
            SELECT id, barcode, product_barcode, name, cost, price, quantity, category, brand
            FROM products
            WHERE 1=1
        '''
        params = []

        if category:
            query += ' AND category = ?'
            params.append(category)

        if brand:
            query += ' AND brand = ?'
            params.append(brand)

        if out_of_stock:
            query += ' AND quantity = 0'

        query += ' ORDER BY name'

        cursor.execute(query, params)
        products = cursor.fetchall()
        conn.close()
        return products

    def clear_all_data(self):
        """Clear all data from database (products and sales)"""
        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()

            # Delete all sales
            cursor.execute('DELETE FROM sales')

            # Delete all products
            cursor.execute('DELETE FROM products')

            # Reset folio counter
            cursor.execute('UPDATE folio_counter SET current_folio = 0 WHERE id = 1')

            conn.commit()
            conn.close()
            return True
        except Exception as e:
            return False

    def get_last_sale_by_folio(self):
        """Get the last sale grouped by folio with all items"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()

        # Get the last folio
        cursor.execute('''
            SELECT folio, timestamp
            FROM sales
            WHERE folio IS NOT NULL
            ORDER BY id DESC
            LIMIT 1
        ''')
        last_sale = cursor.fetchone()

        if not last_sale:
            conn.close()
            return None

        folio, timestamp = last_sale

        # Get all items for this folio
        cursor.execute('''
            SELECT s.product_id, s.quantity, s.total, p.name, p.price
            FROM sales s
            JOIN products p ON s.product_id = p.id
            WHERE s.folio = ?
            ORDER BY s.id
        ''', (folio,))

        items = cursor.fetchall()
        conn.close()

        return {
            'folio': folio,
            'timestamp': timestamp,
            'items': items
        }

    def get_sales_by_date_range(self, start_date, end_date):
        """Get all sales within date range

        Args:
            start_date: String in format "YYYY-MM-DD HH:MM:SS"
            end_date: String in format "YYYY-MM-DD HH:MM:SS"

        Returns:
            List of tuples: (folio, product_name, category, brand, quantity, total, timestamp)
        """
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT s.folio, p.name, p.category, p.brand, s.quantity, s.total, s.timestamp
            FROM sales s
            JOIN products p ON s.product_id = p.id
            WHERE s.timestamp BETWEEN ? AND ?
            ORDER BY s.timestamp DESC
        ''', (start_date, end_date))
        sales = cursor.fetchall()
        conn.close()
        return sales

    def get_top_selling_products(self, start_date, end_date, limit=10):
        """Get top N selling products by quantity sold in date range

        Returns:
            List of tuples: (product_name, category, brand, total_sold, total_revenue, transaction_count)
        """
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT p.name, p.category, p.brand,
                   SUM(s.quantity) as total_sold,
                   SUM(s.total) as total_revenue,
                   COUNT(DISTINCT s.folio) as transaction_count
            FROM sales s
            JOIN products p ON s.product_id = p.id
            WHERE s.timestamp BETWEEN ? AND ?
            GROUP BY s.product_id
            ORDER BY total_sold DESC
            LIMIT ?
        ''', (start_date, end_date, limit))
        products = cursor.fetchall()
        conn.close()
        return products

    def get_sales_summary(self, start_date, end_date):
        """Get summary statistics for date range

        Returns:
            Tuple: (total_transactions, total_items_sold, total_revenue)
        """
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT COUNT(DISTINCT folio) as total_transactions,
                   SUM(quantity) as total_items_sold,
                   SUM(total) as total_revenue
            FROM sales
            WHERE timestamp BETWEEN ? AND ?
        ''', (start_date, end_date))
        summary = cursor.fetchone()
        conn.close()
        return summary if summary else (0, 0, 0.0)

    def get_zero_stock_products(self):
        """Get all products with quantity = 0

        Returns:
            List of tuples: (name, barcode, category, brand)
        """
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT name, barcode, category, brand
            FROM products
            WHERE quantity = 0
            ORDER BY category, name
        ''')
        products = cursor.fetchall()
        conn.close()
        return products


# POS Application
class POSApplication:
    def __init__(self, root):
        self.root = root
        self.root.title("Punto de venta PAME SUSPENSIONES")
        self.root.geometry("900x600")
        
        self.db = Database()
        self.cart = []
        self._init_output_paths()

        # Create notebook for tabs
        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill='both', expand=True, padx=10, pady=10)
        
        # Create tabs
        self.create_pos_tab()
        self.create_inventory_tab()
        self.create_last_receipt_tab()
        self.create_reports_tab()

        # Initialize daily report scheduler
        self.schedule_daily_report()

    def _init_output_paths(self):
        """Initialize receipts directory on Desktop"""
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")

        # Define receipts path on Desktop
        self.receipts_dir = os.path.join(desktop, "recibos")
        self.using_desktop_folder = True  # Track if using Desktop

        # Create directory if it doesn't exist
        try:
            os.makedirs(self.receipts_dir, exist_ok=True)
            # Verify folder is writable
            if not os.path.exists(self.receipts_dir) or not os.access(self.receipts_dir, os.W_OK):
                raise OSError("Folder not writable")
        except OSError as e:
            # Fallback to current directory if Desktop is not accessible
            self.using_desktop_folder = False
            self.receipts_dir = os.path.join(os.getcwd(), "receipts")
            try:
                os.makedirs(self.receipts_dir, exist_ok=True)
            except OSError:
                # Last resort: use temp directory
                import tempfile
                self.receipts_dir = os.path.join(tempfile.gettempdir(), "pos_receipts")
                os.makedirs(self.receipts_dir, exist_ok=True)

            # Log the fallback (don't show dialog during init)
            print(f"WARNING: Using fallback receipts folder: {self.receipts_dir}")

    def create_pos_tab(self):
        """Create Point of Sale tab"""
        pos_frame = ttk.Frame(self.notebook)
        self.notebook.add(pos_frame, text="Venta/Salida de Inventario")
        
        # Barcode scanner input
        input_frame = ttk.Frame(pos_frame)
        input_frame.pack(pady=10, padx=10, fill='x')
        
        ttk.Label(input_frame, text="Escanéa el código de barras para vender/restar:", font=('Arial', 12)).pack(side='left', padx=5)
        self.barcode_entry = ttk.Entry(input_frame, font=('Arial', 12), width=30)
        self.barcode_entry.pack(side='left', padx=5)
        self.barcode_entry.bind('<Return>', self.scan_product)
        self.barcode_entry.focus()
        
        ttk.Button(input_frame, text="Añadir Producto", 
                  command=lambda: self.scan_product(None)).pack(side='left', padx=5)
        
        # Cart display
        cart_frame = ttk.Frame(pos_frame)
        cart_frame.pack(pady=10, padx=10, fill='both', expand=True)

        ttk.Label(cart_frame, text="Carrito de Compras", font=('Arial', 14, 'bold')).pack()

        # Cart tree view
        columns = ('Código', 'Producto', 'Cantidad', 'Precio', 'Subtotal')
        self.cart_tree = ttk.Treeview(cart_frame, columns=columns, show='headings', height=15)

        # Set column headings and widths
        self.cart_tree.heading('Código', text='Código')
        self.cart_tree.heading('Producto', text='Producto')
        self.cart_tree.heading('Cantidad', text='Cantidad')
        self.cart_tree.heading('Precio', text='Precio')
        self.cart_tree.heading('Subtotal', text='Subtotal')

        self.cart_tree.column('Código', width=100)
        self.cart_tree.column('Producto', width=200)
        self.cart_tree.column('Cantidad', width=100)
        self.cart_tree.column('Precio', width=100)
        self.cart_tree.column('Subtotal', width=100)

        self.cart_tree.pack(fill='both', expand=True)

        # Bind double-click to edit quantity
        self.cart_tree.bind('<Double-1>', self.edit_cart_quantity)
        
        # Total and buttons
        bottom_frame = ttk.Frame(pos_frame)
        bottom_frame.pack(pady=10, padx=10, fill='x')
        
        self.total_label = ttk.Label(bottom_frame, text="Total: $0.00",
                                     font=('Arial', 16, 'bold'))
        self.total_label.pack(side='left', padx=20)

        ttk.Button(bottom_frame, text="Pagar",
                  command=self.checkout).pack(side='right', padx=5)
        ttk.Button(bottom_frame, text="Limpiar Carrito",
                  command=self.clear_cart).pack(side='right', padx=5)
        ttk.Button(bottom_frame, text="Quitar Selección",
                  command=self.remove_cart_item).pack(side='right', padx=5)
    
    def create_inventory_tab(self):
        """Create Inventory Dashboard tab"""
        inv_frame = ttk.Frame(self.notebook)
        self.notebook.add(inv_frame, text="Entrada y Busqueda de Inventario")

        ttk.Label(inv_frame, text="Inventario Pame",
                 font=('Arial', 14, 'bold')).pack(pady=10)

        # Barcode scanner input for inventory management
        inv_input_frame = ttk.Frame(inv_frame)
        inv_input_frame.pack(pady=10, padx=10, fill='x')

        ttk.Label(inv_input_frame, text="Escanéa código para meter/sumar inventario:", font=('Arial', 11)).pack(side='left', padx=5)
        self.inv_barcode_entry = ttk.Entry(inv_input_frame, font=('Arial', 11), width=30)
        self.inv_barcode_entry.pack(side='left', padx=5)
        self.inv_barcode_entry.bind('<Return>', self.scan_product_inventory)

        ttk.Button(inv_input_frame, text="Procesar",
                  command=lambda: self.scan_product_inventory(None)).pack(side='left', padx=5)

        # Search frame
        search_frame = ttk.Frame(inv_frame)
        search_frame.pack(pady=10, padx=10, fill='x')

        ttk.Label(search_frame, text="Buscar producto (Clave o Código de barras):", font=('Arial', 11)).pack(side='left', padx=5)
        self.search_entry = ttk.Entry(search_frame, font=('Arial', 11), width=30)
        self.search_entry.pack(side='left', padx=5)
        self.search_entry.bind('<Return>', lambda _: self.search_product())

        ttk.Button(search_frame, text="Buscar",
                  command=self.search_product).pack(side='left', padx=5)

        # Filter frame
        filter_frame = ttk.Frame(inv_frame)
        filter_frame.pack(pady=5, padx=10, fill='x')

        ttk.Label(filter_frame, text="Filtrar por:", font=('Arial', 11, 'bold')).pack(side='left', padx=5)

        ttk.Label(filter_frame, text="Categoría:", font=('Arial', 10)).pack(side='left', padx=5)
        self.category_filter = ttk.Combobox(filter_frame, font=('Arial', 10), width=15, state='readonly')
        self.category_filter.pack(side='left', padx=5)
        self.category_filter.bind('<<ComboboxSelected>>', self.on_category_changed)

        ttk.Label(filter_frame, text="Marca:", font=('Arial', 10)).pack(side='left', padx=5)
        self.brand_filter = ttk.Combobox(filter_frame, font=('Arial', 10), width=15, state='readonly')
        self.brand_filter.pack(side='left', padx=5)

        # Out of stock filter checkbox
        self.out_of_stock_var = tk.BooleanVar()
        ttk.Checkbutton(filter_frame, text="Sin Existencias",
                       variable=self.out_of_stock_var,
                       onvalue=True, offvalue=False).pack(side='left', padx=10)

        ttk.Button(filter_frame, text="Aplicar Filtros",
                  command=self.apply_filters).pack(side='left', padx=5)
        ttk.Button(filter_frame, text="Limpiar Filtros",
                  command=self.clear_filters).pack(side='left', padx=5)

        # Action buttons frame
        action_buttons_frame = ttk.Frame(inv_frame)
        action_buttons_frame.pack(pady=5)

        ttk.Button(action_buttons_frame, text="Refresh",
                  command=self.refresh_inventory).pack(side='left', padx=5)
        ttk.Button(action_buttons_frame, text="Importar XLSX",
                  command=self.import_from_xlsx).pack(side='left', padx=5)
        ttk.Button(action_buttons_frame, text="Editar Producto",
                  command=self.edit_product_full).pack(side='left', padx=5)
        ttk.Button(action_buttons_frame, text="Eliminar Producto",
                  command=self.delete_selected_product).pack(side='left', padx=5)
        ttk.Button(action_buttons_frame, text="Limpiar BD",
                  command=self.clear_database).pack(side='left', padx=5)

        # Inventory tree view
        columns = ('ID', 'Código', 'Código de barras', 'Descripción', 'Costo', 'Precio de venta', 'Cantidad', 'Categoría', 'Marca')
        self.inv_tree = ttk.Treeview(inv_frame, columns=columns, show='headings', height=20)

        for col in columns:
            self.inv_tree.heading(col, text=col)
            if col == 'Producto':
                self.inv_tree.column(col, width=200)
            else:
                self.inv_tree.column(col, width=100)

        # Configure tag for out-of-stock items (dark red)
        self.inv_tree.tag_configure('out_of_stock', foreground='darkred')

        self.inv_tree.pack(fill='both', expand=True, padx=10, pady=10)

        # Bind double-click to edit product
        self.inv_tree.bind('<Double-1>', lambda e: self.edit_product_full())

        self.refresh_inventory()

    def create_last_receipt_tab(self):
        """Create Last Receipt tab for viewing and printing the last sale"""
        receipt_frame = ttk.Frame(self.notebook)
        self.notebook.add(receipt_frame, text="Imprimir Ticket")

        ttk.Label(receipt_frame, text="Imprimir Ticket de Venta",
                 font=('Arial', 14, 'bold')).pack(pady=15)

        # Buttons frame
        buttons_frame = ttk.Frame(receipt_frame)
        buttons_frame.pack(pady=10)

        ttk.Button(buttons_frame, text="Cargar Último Ticket",
                  command=self.load_last_receipt).pack(side='left', padx=5)
        ttk.Button(buttons_frame, text="Guardar PDF",
                  command=self.print_last_receipt).pack(side='left', padx=5)
        ttk.Button(buttons_frame, text="Copiar al Portapapeles",
                  command=self.copy_last_receipt).pack(side='left', padx=5)

        # Receipt display frame
        display_frame = ttk.Frame(receipt_frame)
        display_frame.pack(fill='both', expand=True)

        # Scrollbar
        scrollbar = ttk.Scrollbar(display_frame)
        scrollbar.pack(side='right', fill='y')

        # Text widget for receipt display
        self.last_receipt_text = tk.Text(display_frame, font=('Courier New', 5),
                                        wrap='none', yscrollcommand=scrollbar.set,
                                        state='disabled')
        self.last_receipt_text.pack(side='left', fill='both', expand=True)
        scrollbar.config(command=self.last_receipt_text.yview)

        # Store the last receipt content
        self.current_receipt_content = ""

        # Load the last receipt automatically
        self.root.after(100, self.load_last_receipt)

    def create_reports_tab(self):
        """Create reports tab with manual report generation"""
        report_frame = ttk.Frame(self.notebook)
        self.notebook.add(report_frame, text="Reportes")

        # Title
        ttk.Label(report_frame, text="Generación de Reportes",
                 font=('Arial', 14, 'bold')).pack(pady=10)

        # Instructions
        instruction_text = "Generar reportes en PDF con resumen de ventas y productos sin stock."
        ttk.Label(report_frame, text=instruction_text,
                 font=('Arial', 10)).pack(pady=5)

        # Date selection frame
        date_frame = ttk.Frame(report_frame)
        date_frame.pack(pady=10)

        ttk.Label(date_frame, text="Fecha del reporte:",
                 font=('Arial', 10)).pack(side='left', padx=5)

        # Date entry (format: YYYY-MM-DD)
        self.report_date_var = tk.StringVar()
        from datetime import datetime
        self.report_date_var.set(datetime.now().strftime('%Y-%m-%d'))

        date_entry = ttk.Entry(date_frame, textvariable=self.report_date_var, width=15)
        date_entry.pack(side='left', padx=5)

        ttk.Label(date_frame, text="(formato: YYYY-MM-DD)",
                 font=('Arial', 8, 'italic')).pack(side='left', padx=5)

        # Buttons frame
        button_frame = ttk.Frame(report_frame)
        button_frame.pack(pady=20)

        # Generate report button
        ttk.Button(button_frame, text="Generar Reporte",
                  command=self.manual_generate_report).pack(side='left', padx=10)

        # Today button (shortcut)
        ttk.Button(button_frame, text="Reporte de Hoy",
                  command=self.generate_today_report).pack(side='left', padx=10)

        # Yesterday button (shortcut)
        ttk.Button(button_frame, text="Reporte de Ayer",
                  command=self.generate_yesterday_report).pack(side='left', padx=10)

        # Status label
        self.report_status_label = ttk.Label(report_frame, text="",
                                            font=('Arial', 10, 'italic'))
        self.report_status_label.pack(pady=10)

    def manual_generate_report(self):
        """Generate report for user-specified date"""
        from datetime import datetime

        try:
            # Parse date from entry
            date_str = self.report_date_var.get()
            report_date = datetime.strptime(date_str, '%Y-%m-%d').date()

            # Generate report
            self.report_status_label.config(text="Generando reporte...")
            self.root.update()

            filename = self.generate_sales_report_pdf(report_date)

            if filename:
                self.report_status_label.config(text=f"✓ Reporte generado: {filename}")
                messagebox.showinfo("Éxito", f"Reporte generado exitosamente:\n{filename}")

                # Open folder
                import os
                os.startfile(os.path.dirname(os.path.abspath(filename)))
            else:
                self.report_status_label.config(text="✗ Error al generar reporte")

        except ValueError:
            messagebox.showerror("Error", "Formato de fecha inválido. Use: YYYY-MM-DD")
            self.report_status_label.config(text="✗ Formato de fecha inválido")
        except Exception as e:
            messagebox.showerror("Error", f"Error al generar reporte: {e}")
            self.report_status_label.config(text=f"✗ Error: {e}")

    def generate_today_report(self):
        """Generate report for today"""
        from datetime import datetime
        self.report_date_var.set(datetime.now().strftime('%Y-%m-%d'))
        self.manual_generate_report()

    def generate_yesterday_report(self):
        """Generate report for yesterday"""
        from datetime import datetime, timedelta
        yesterday = datetime.now() - timedelta(days=1)
        self.report_date_var.set(yesterday.strftime('%Y-%m-%d'))
        self.manual_generate_report()

    def scan_product(self, event):
        """Handle barcode scan in POS tab - Add to cart with partial matching support"""
        barcode = self.barcode_entry.get().strip()

        if not barcode:
            return

        # 1. Try exact Código de barras match
        product = self.db.get_product_by_product_barcode(barcode)
        if product:
            self.add_product_to_cart(product)
            self.barcode_entry.delete(0, tk.END)
            self.barcode_entry.focus()
            return

        # 2. Try exact Clave match
        product = self.db.get_product_by_barcode(barcode)
        if product:
            self.add_product_to_cart(product)
            self.barcode_entry.delete(0, tk.END)
            self.barcode_entry.focus()
            return

        # 3. Try partial Clave match
        products = self.db.search_products_by_clave_partial(barcode)
        if products:
            if len(products) == 1:
                # Auto-select if only one match
                self.add_product_to_cart(products[0])
            else:
                # Show selection dialog for multiple matches
                self.show_product_selection_dialog(products, barcode, self.add_product_to_cart)
            self.barcode_entry.delete(0, tk.END)
            self.barcode_entry.focus()
            return

        # 4. Try partial Código de barras match
        products = self.db.search_products_by_barcode_partial(barcode)
        if products:
            if len(products) == 1:
                # Auto-select if only one match
                self.add_product_to_cart(products[0])
            else:
                # Show selection dialog for multiple matches
                self.show_product_selection_dialog(products, barcode, self.add_product_to_cart)
            self.barcode_entry.delete(0, tk.END)
            self.barcode_entry.focus()
            return

        # 5. Not found
        messagebox.showerror("Error", f"Producto con código '{barcode}' no encontrado!")
        self.barcode_entry.delete(0, tk.END)
        self.barcode_entry.focus()

    def add_product_to_cart(self, product):
        """Helper method to add a product to the cart"""
        product_id, barcode_val, product_barcode_val, name, cost, price, quantity, category, brand = product

        # Check if product already exists in cart
        existing_item = None
        for item in self.cart:
            if item['id'] == product_id:
                existing_item = item
                break

        if existing_item:
            # Product exists in cart - calculate new total quantity
            new_quantity = existing_item['quantity'] + 1

            # Validate against available stock
            if new_quantity > quantity:
                messagebox.showwarning(
                    "Stock Insuficiente",
                    f"Solo hay {quantity} unidades disponibles de '{name}'"
                )
                return

            # Update quantity if validation passes
            existing_item['quantity'] = new_quantity
            self.update_cart_display()
        else:
            # New product - check if stock is available
            if quantity > 0:
                self.cart.append({
                    'id': product_id,
                    'barcode': barcode_val,
                    'name': name,
                    'price': price,
                    'quantity': 1
                })
                self.update_cart_display()
            else:
                messagebox.showwarning("Agotado", f"'{name}' está agotado!")

    def show_product_selection_dialog(self, products, search_term, callback):
        """Display dialog to select from multiple matching products"""
        dialog = tk.Toplevel(self.root)
        dialog.title("Seleccionar Producto")
        dialog.geometry("600x400")
        dialog.transient(self.root)
        dialog.grab_set()

        ttk.Label(dialog, text=f"Múltiples productos encontrados para '{search_term}'",
                 font=('Arial', 12, 'bold')).pack(pady=15)

        # Create frame for product list
        list_frame = ttk.Frame(dialog)
        list_frame.pack(pady=10, padx=20, fill='both', expand=True)

        # Create listbox with scrollbar
        scrollbar = ttk.Scrollbar(list_frame)
        scrollbar.pack(side='right', fill='y')

        # Use a Treeview for better display
        columns = ('Clave', 'Nombre', 'Marca', 'Precio', 'Stock', 'Código de barras')
        product_tree = ttk.Treeview(list_frame, columns=columns, show='headings',
                                    yscrollcommand=scrollbar.set, height=10)

        # Configure column headings
        product_tree.heading('Clave', text='Clave')
        product_tree.heading('Nombre', text='Nombre')
        product_tree.heading('Marca', text='Marca')
        product_tree.heading('Precio', text='Precio')
        product_tree.heading('Stock', text='Stock')
        product_tree.heading('Código de barras', text='Código de barras')

        # Configure column widths
        product_tree.column('Clave', width=100)
        product_tree.column('Nombre', width=150)
        product_tree.column('Marca', width=100)
        product_tree.column('Precio', width=80)
        product_tree.column('Stock', width=60)
        product_tree.column('Código de barras', width=110)

        scrollbar.config(command=product_tree.yview)
        product_tree.pack(fill='both', expand=True)

        # Insert products into tree
        product_map = {}  # Map tree item IDs to products
        for product in products:
            product_id, barcode, product_barcode, name, cost, price, quantity, category, brand = product
            item_id = product_tree.insert('', 'end', values=(
                barcode,
                name,
                brand,
                f"${price:.1f}",
                quantity,
                product_barcode if product_barcode else "N/A"
            ))
            product_map[item_id] = product

        # Select first item by default
        first_item = product_tree.get_children()[0] if product_tree.get_children() else None
        if first_item:
            product_tree.selection_set(first_item)
            product_tree.focus(first_item)

        # Double-click to select
        def on_double_click(event):
            select_product()

        product_tree.bind('<Double-1>', on_double_click)

        # Buttons frame
        button_frame = ttk.Frame(dialog)
        button_frame.pack(pady=15)

        def select_product():
            selection = product_tree.selection()
            if selection:
                selected_product = product_map[selection[0]]
                dialog.destroy()
                callback(selected_product)
            else:
                messagebox.showwarning("Sin Selección", "Por favor seleccione un producto")

        ttk.Button(button_frame, text="Seleccionar", command=select_product).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Cancelar", command=dialog.destroy).pack(side='left', padx=5)

        # Bind Enter key to select
        dialog.bind('<Return>', lambda e: select_product())
        dialog.bind('<Escape>', lambda e: dialog.destroy())

    def update_cart_display(self):
        """Update cart tree view"""
        self.cart_tree.delete(*self.cart_tree.get_children())

        total = 0
        for item in self.cart:
            subtotal = item['price'] * item['quantity']
            total += subtotal
            self.cart_tree.insert('', 'end', values=(
                item['barcode'],
                item['name'],
                item['quantity'],
                f"${item['price']:.1f}",
                f"${subtotal:.1f}"
            ))

        self.total_label.config(text=f"Total: ${total:.1f}")
    
    def clear_cart(self):
        """Clear the shopping cart"""
        self.cart = []
        self.update_cart_display()

    def edit_cart_quantity(self, event):
        """Edit quantity of selected cart item via double-click"""
        selection = self.cart_tree.selection()
        if not selection:
            return

        # Get the index of the selected item
        item_id = selection[0]
        item_index = self.cart_tree.index(item_id)

        if item_index >= len(self.cart):
            return

        cart_item = self.cart[item_index]

        # Create edit dialog
        dialog = tk.Toplevel(self.root)
        dialog.title("Editar Producto")
        dialog.geometry("400x400")
        dialog.transient(self.root)
        dialog.grab_set()

        ttk.Label(dialog, text="Editar Producto",
                 font=('Arial', 12, 'bold')).pack(pady=15)

        # Product info
        info_frame = ttk.Frame(dialog)
        info_frame.pack(pady=10)

        ttk.Label(info_frame, text=f"Código: {cart_item['barcode']}",
                 font=('Arial', 10)).pack()
        ttk.Label(info_frame, text=f"Producto: {cart_item['name']}",
                 font=('Arial', 10)).pack()

        # Price editing
        price_frame = ttk.Frame(info_frame)
        price_frame.pack(pady=5)
        ttk.Label(price_frame, text="Precio unitario: $",
                 font=('Arial', 10)).pack(side='left')
        price_var = tk.StringVar(value=str(cart_item['price']))
        price_entry = ttk.Entry(price_frame, textvariable=price_var, width=10, font=('Arial', 10))
        price_entry.pack(side='left', padx=5)

        ttk.Label(info_frame, text=f"Cantidad actual: {cart_item['quantity']}",
                 font=('Arial', 10)).pack(pady=5)

        # Visual indicator for price editing
        ttk.Label(info_frame, text="(Edite el precio para aplicar descuentos especiales)",
                 font=('Arial', 8, 'italic')).pack()

        # Quantity entry
        entry_frame = ttk.Frame(dialog)
        entry_frame.pack(pady=10)

        ttk.Label(entry_frame, text="Nueva cantidad:", font=('Arial', 10)).pack(side='left', padx=5)
        qty_entry = ttk.Entry(entry_frame, font=('Arial', 10), width=10)
        qty_entry.insert(0, str(cart_item['quantity']))
        qty_entry.pack(side='left', padx=5)
        qty_entry.select_range(0, tk.END)
        qty_entry.focus()

        def save_quantity():
            try:
                # Validate quantity
                new_qty = int(qty_entry.get().strip())
                if new_qty <= 0:
                    messagebox.showerror("Error", "La cantidad debe ser mayor a 0")
                    return

                # Validate and round price
                new_price = float(price_var.get().strip())
                if new_price <= 0:
                    messagebox.showerror("Error", "El precio debe ser mayor a 0")
                    return

                # Round to 1 decimal place (consistent with price rounding feature)
                new_price = round_price(new_price)

                # Check stock availability
                product_id = cart_item['id']
                conn = sqlite3.connect(self.db.db_name)
                cursor = conn.cursor()
                cursor.execute('SELECT quantity FROM products WHERE id = ?', (product_id,))
                stock = cursor.fetchone()[0]
                conn.close()

                if new_qty > stock:
                    messagebox.showwarning("Stock Insuficiente",
                                         f"Solo hay {stock} unidades disponibles")
                    return

                # Update cart with both quantity and price
                self.cart[item_index]['quantity'] = new_qty
                self.cart[item_index]['price'] = new_price
                self.update_cart_display()
                dialog.destroy()

            except ValueError:
                messagebox.showerror("Error", "Ingrese números válidos")

        # Buttons
        button_frame = ttk.Frame(dialog)
        button_frame.pack(pady=15)

        ttk.Button(button_frame, text="Guardar", command=save_quantity).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Cancelar", command=dialog.destroy).pack(side='left', padx=5)

        # Bind Enter key
        qty_entry.bind('<Return>', lambda e: save_quantity())

    def remove_cart_item(self):
        """Remove selected item from cart"""
        selection = self.cart_tree.selection()
        if not selection:
            messagebox.showwarning("Sin Selección", "Seleccione un producto para quitar")
            return

        # Get the index of the selected item
        item_id = selection[0]
        item_index = self.cart_tree.index(item_id)

        if item_index >= len(self.cart):
            return

        # Confirm removal
        cart_item = self.cart[item_index]
        result = messagebox.askyesno("Confirmar",
                                     f"¿Quitar '{cart_item['name']}' del carrito?")

        if result:
            self.cart.pop(item_index)
            self.update_cart_display()

    def edit_product_full(self):
        """Edit all fields of selected product"""
        selection = self.inv_tree.selection()
        if not selection:
            messagebox.showwarning("Sin Selección", "Por favor seleccione un producto para editar")
            return

        # Get selected item values
        item_id = selection[0]
        values = self.inv_tree.item(item_id, 'values')

        if not values:
            return

        product_id, barcode, product_barcode, name, cost, price, quantity, category, brand = values

        # Create edit dialog
        dialog = tk.Toplevel(self.root)
        dialog.title("Editar Producto")
        dialog.geometry("450x500")
        dialog.transient(self.root)
        dialog.grab_set()

        ttk.Label(dialog, text="Editar Información del Producto",
                 font=('Arial', 14, 'bold')).pack(pady=15)

        # Form frame
        form_frame = ttk.Frame(dialog)
        form_frame.pack(pady=10, padx=20, fill='both', expand=True)

        fields = [
            ("Clave (Código Interno):", "barcode", str(barcode)),
            ("Código de barras:", "product_barcode", str(product_barcode)),
            ("Nombre del Producto:", "name", str(name)),
            ("Costo ($):", "cost", str(cost)),
            ("Precio de Venta ($):", "price", str(price)),
            ("Cantidad:", "quantity", str(quantity)),
            ("Categoría:", "category", str(category)),
            ("Marca:", "brand", str(brand))
        ]

        entries = {}

        for i, (label, key, value) in enumerate(fields):
            ttk.Label(form_frame, text=label, font=('Arial', 10)).grid(
                row=i, column=0, sticky='e', padx=5, pady=10)
            entry = ttk.Entry(form_frame, font=('Arial', 10), width=30)
            entry.grid(row=i, column=1, padx=5, pady=10, sticky='ew')
            entry.insert(0, value)
            entries[key] = entry

        form_frame.columnconfigure(1, weight=1)

        # Focus on first field
        entries['barcode'].focus()
        entries['barcode'].select_range(0, tk.END)

        def save_product():
            new_barcode = entries['barcode'].get().strip()
            new_product_barcode = entries['product_barcode'].get().strip()
            new_name = entries['name'].get().strip()
            new_cost_str = entries['cost'].get().strip() or "0"
            new_price_str = entries['price'].get().strip()
            new_quantity_str = entries['quantity'].get().strip()
            new_category = entries['category'].get().strip() or "General"
            new_brand = entries['brand'].get().strip() or "General"

            if not all([new_barcode, new_name, new_price_str, new_quantity_str]):
                messagebox.showerror("Error", "Por favor complete todos los campos requeridos!")
                return

            try:
                new_cost = float(new_cost_str)
                new_price = float(new_price_str)
                new_quantity = int(new_quantity_str)

                if new_cost < 0:
                    messagebox.showerror("Error", "El costo no puede ser negativo")
                    return

                if new_price <= 0:
                    messagebox.showerror("Error", "El precio debe ser mayor a 0")
                    return

                if new_quantity < 0:
                    messagebox.showerror("Error", "La cantidad no puede ser negativa")
                    return

            except ValueError:
                messagebox.showerror("Error", "Costo, precio o cantidad inválidos!")
                return

            # Update database
            if self.db.update_product(int(product_id), new_barcode, new_name, new_price, new_quantity, new_category, new_cost, new_brand, new_product_barcode):
                messagebox.showinfo("Actualizado",
                                  f"Producto '{new_name}' actualizado exitosamente")
                self.refresh_inventory()
                dialog.destroy()
            else:
                messagebox.showerror("Error",
                                   "No se pudo actualizar el producto.\n"
                                   "La clave puede ya existir en otro producto.")

        # Buttons frame
        button_frame = ttk.Frame(dialog)
        button_frame.pack(pady=15)

        ttk.Button(button_frame, text="Guardar", command=save_product).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Cancelar", command=dialog.destroy).pack(side='left', padx=5)

        # Bind Enter key to save (optional, might be annoying in multi-field form)
        # dialog.bind('<Return>', lambda e: save_product())

    def load_last_receipt(self):
        """Load and display the last receipt"""
        last_sale = self.db.get_last_sale_by_folio()

        if not last_sale:
            self.last_receipt_text.config(state='normal')
            self.last_receipt_text.delete('1.0', tk.END)
            self.last_receipt_text.insert('1.0', "No hay tickets disponibles.\n\nRealice una venta para generar un ticket.")
            self.last_receipt_text.config(state='disabled')
            self.current_receipt_content = ""
            return

        # Reconstruct cart items from database
        cart_items = []
        total = 0
        for item in last_sale['items']:
            product_id, quantity, item_total, name, price = item
            cart_items.append({
                'id': product_id,
                'name': name,
                'price': price,
                'quantity': quantity
            })
            total += item_total

        # Generate receipt
        receipt_text = self.generate_receipt(last_sale['folio'], cart_items, total)

        # Display receipt
        self.last_receipt_text.config(state='normal')
        self.last_receipt_text.delete('1.0', tk.END)
        self.last_receipt_text.insert('1.0', receipt_text)
        self.last_receipt_text.config(state='disabled')

        # Store for printing/copying
        self.current_receipt_content = receipt_text

        # Last receipt loaded silently (removed startup popup)

    def print_last_receipt(self):
        """Save/print the currently displayed receipt as PDF"""
        if not self.current_receipt_content:
            messagebox.showwarning("Sin Ticket", "No hay ningún ticket cargado para imprimir.")
            return

        try:
            import os

            # Get last sale data to reconstruct PDF
            last_sale = self.db.get_last_sale_by_folio()
            if not last_sale:
                messagebox.showerror("Error", "No se pudo cargar la información del ticket.")
                return

            # Reconstruct cart items
            cart_items = []
            total = 0
            for item in last_sale['items']:
                product_id, quantity, item_total, name, price = item
                cart_items.append({
                    'id': product_id,
                    'name': name,
                    'price': price,
                    'quantity': quantity
                })
                total += item_total

            folio = last_sale['folio']
            pdf_filename = os.path.join(self.receipts_dir, f"ticket_{folio}_reprint_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf")

            # Generate PDF
            self.generate_receipt_pdf(folio, cart_items, total, pdf_filename)

            # Verify file was created
            if not os.path.exists(pdf_filename):
                raise FileNotFoundError(f"PDF file was not created: {pdf_filename}")

            # Get user-friendly location description
            if self.using_desktop_folder:
                location_desc = "Escritorio\\recibos"
            else:
                location_desc = "Carpeta del programa\\receipts"

            messagebox.showinfo("Guardado",
                              f"Ticket PDF guardado exitosamente!\n\n"
                              f"Ubicación: {location_desc}\n"
                              f"Ruta completa: {os.path.abspath(self.receipts_dir)}\n"
                              f"Archivo: {os.path.basename(pdf_filename)}\n\n"
                              f"Para imprimir, abra el archivo PDF.")

            # Ask if user wants to open the folder
            result = messagebox.askyesno(
                "Abrir Carpeta",
                "¿Desea abrir la carpeta de recibos?"
            )
            if result:
                import subprocess
                # Open folder in Windows Explorer
                subprocess.Popen(f'explorer /select,"{os.path.abspath(pdf_filename)}"')

        except Exception as e:
            messagebox.showerror("Error", f"No se pudo guardar el ticket PDF:\n{str(e)}")

    def copy_last_receipt(self):
        """Copy the currently displayed receipt to clipboard"""
        if not self.current_receipt_content:
            messagebox.showwarning("Sin Ticket", "No hay ningún ticket cargado para copiar.")
            return

        self.root.clipboard_clear()
        self.root.clipboard_append(self.current_receipt_content)
        messagebox.showinfo("Copiado", "Ticket copiado al portapapeles")

    def generate_receipt(self, folio, cart_items, total):
        """Generate receipt text with business information"""
        receipt_lines = []

        # Business header
        receipt_lines.append("=" * 12)
        receipt_lines.append("PAME SUSPENSIONES")
        receipt_lines.append("=" * 12)
        receipt_lines.append("Av. José María Morelos No.39 Torres de Potrero")
        receipt_lines.append("C.P.01840 Alvaro Obregón, CDMX")
        receipt_lines.append("Tels: 55-8952-1039 / 55-8926-0347")
        # receipt_lines.append("RFC: XAXX010101000")

        # Receipt info
        receipt_lines.append(f"FOLIO: {folio}")
        receipt_lines.append(f"FECHA: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        # Items
        for item in cart_items:
            name = item['name']
            qty = item['quantity']
            price = item['price']

            receipt_lines.append("")  # Blank line before each product
            receipt_lines.append(f"Producto: {name}")
            receipt_lines.append(f"Cantidad: {qty}")
            receipt_lines.append(f"Precio: ${price:.1f}")

        # Total
        receipt_lines.append(f"TOTAL: ${total:.1f}")
        receipt_lines.append("")

        # Footer
        receipt_lines.append("=" * 12)

        return "\n".join(receipt_lines)

    def generate_receipt_pdf(self, folio, cart_items, total, filename):
        """Generate PDF receipt with business information - compact thermal format"""

        # Create PDF with narrow width for thermal printer (80mm x variable height)
        pdf = FPDF(orientation='P', unit='mm', format=(80, 200))
        pdf.add_page()

        # Set narrow margins for compact receipt
        pdf.set_margins(0, 0, 3)
        pdf.set_auto_page_break(auto=True, margin=0)

        # Helper function for centered text
        # def add_left_text(text, font_size=7, bold=False):
        #     style = 'B' if bold else ''
        #     pdf.set_font('Courier', style, font_size)
        #     pdf.cell(74, 3, text, 0, 1, 'C')

        # Helper function for left-aligned text
        def add_left_text(text, font_size=6):
            pdf.set_font('Courier', '', font_size)
            pdf.cell(74, 3, text, 0, 1, 'L')

        # Business header
        add_left_text('=' * 32, 8)
        add_left_text('PAME SUSPENSIONES', 8)
        add_left_text('=' * 32, 8)
        add_left_text('', 8)
        add_left_text('Av. José María Morelos No.39 Torres de Potrero', 8)
        add_left_text('C.P.01840 Alvaro Obregón, CDMX', 8)
        add_left_text('Tels: 55-8952-1039 / 55-8926-0347', 8)

        # Add spacing
        pdf.ln(1)

        # Receipt info
        add_left_text(f'FOLIO: {folio}', 10)
        add_left_text(f'FECHA: {datetime.now().strftime("%Y-%m-%d %H:%M")}', 10)

        # Add separator
        pdf.ln(1)

        # Items
        for item in cart_items:
            name = item['name']
            qty = item['quantity']
            price = item['price']

            add_left_text(f'Producto: {name}', 10)
            add_left_text(f'Cantidad: {qty}', 10)
            add_left_text(f'Precio: ${price:.1f}', 10)
            pdf.ln(0.5)

        # Total
        pdf.ln(1)
        add_left_text('=' * 32, 8)
        add_left_text(f'TOTAL: ${total:.1f}', 10)
        add_left_text('=' * 32, 8)

        # Footer
        pdf.ln(1)
        add_left_text('Gracias por su compra!', 8)

        # Save PDF
        pdf.output(filename)

        return filename

    def generate_sales_report_pdf(self, report_date=None):
        """Generate daily sales report PDF

        Args:
            report_date: datetime.date object (defaults to today)

        Returns:
            str: Path to generated PDF file, or None if error
        """
        import os
        from datetime import datetime, timedelta

        # Default to today if no date specified
        if report_date is None:
            report_date = datetime.now().date()

        # Create reports directory if it doesn't exist
        if not os.path.exists('reports'):
            os.makedirs('reports')

        # Define date range for report (full day)
        start_datetime = f"{report_date} 00:00:00"
        end_datetime = f"{report_date} 23:59:59"

        # Get data from database
        try:
            top_products = self.db.get_top_selling_products(start_datetime, end_datetime, limit=10)
            sales_summary = self.db.get_sales_summary(start_datetime, end_datetime)
            zero_stock = self.db.get_zero_stock_products()
        except Exception as e:
            messagebox.showerror("Error", f"Error querying database: {e}")
            return None

        # Create PDF (A4 size for full report, not thermal)
        pdf = FPDF(orientation='P', unit='mm', format='A4')
        pdf.add_page()
        pdf.set_margins(15, 15, 15)

        # Helper function for text
        def add_text(text, font='Arial', size=10, style='', align='L'):
            pdf.set_font(font, style, size)
            pdf.cell(0, 6, text, 0, 1, align)

        # Report Header
        add_text("REPORTE DIARIO DE VENTAS", 'Arial', 16, 'B', 'C')
        pdf.ln(2)
        add_text(f"Fecha: {report_date.strftime('%d/%m/%Y')}", 'Arial', 12, '', 'C')
        pdf.ln(5)

        # Sales Summary Section
        add_text("RESUMEN DE VENTAS", 'Arial', 14, 'B')
        pdf.ln(2)
        total_trans, total_items, total_revenue = sales_summary
        add_text(f"Total de transacciones: {total_trans or 0}")
        add_text(f"Total de productos vendidos: {total_items or 0}")
        add_text(f"Ingresos totales: ${total_revenue or 0:.1f}")
        pdf.ln(5)

        # Top Selling Products Section
        add_text("TOP 10 PRODUCTOS MAS VENDIDOS", 'Arial', 14, 'B')
        pdf.ln(2)

        if top_products:
            # Table header
            pdf.set_fill_color(200, 200, 200)
            pdf.set_font('Arial', 'B', 9)
            pdf.cell(80, 6, 'Producto', 1, 0, 'L', True)
            pdf.cell(30, 6, 'Unidades', 1, 0, 'C', True)
            pdf.cell(35, 6, 'Ingresos', 1, 0, 'C', True)
            pdf.cell(35, 6, 'Transacciones', 1, 1, 'C', True)

            # Table rows
            pdf.set_font('Arial', '', 8)
            for product in top_products:
                name, category, brand, total_sold, total_rev, trans_count = product
                pdf.cell(80, 6, name[:35], 1, 0, 'L')
                pdf.cell(30, 6, str(int(total_sold)), 1, 0, 'C')
                pdf.cell(35, 6, f"${total_rev:.1f}", 1, 0, 'C')
                pdf.cell(35, 6, str(trans_count), 1, 1, 'C')
        else:
            add_text("No hay ventas registradas para esta fecha.", 'Arial', 10, 'I')

        pdf.ln(5)

        # Zero Stock Section
        add_text("PRODUCTOS SIN STOCK", 'Arial', 14, 'B')
        pdf.ln(2)

        if zero_stock:
            pdf.set_fill_color(200, 200, 200)
            pdf.set_font('Arial', 'B', 9)
            pdf.cell(80, 6, 'Producto', 1, 0, 'L', True)
            pdf.cell(50, 6, 'Codigo', 1, 0, 'L', True)
            pdf.cell(50, 6, 'Categoria', 1, 1, 'L', True)

            pdf.set_font('Arial', '', 8)
            for product in zero_stock:
                name, barcode, category, brand = product
                pdf.cell(80, 6, name[:35], 1, 0, 'L')
                pdf.cell(50, 6, barcode[:20], 1, 0, 'L')
                pdf.cell(50, 6, (category or '')[:20], 1, 1, 'L')
        else:
            add_text("No hay productos sin stock.", 'Arial', 10, 'I')

        # Footer
        pdf.ln(10)
        pdf.set_font('Arial', 'I', 8)
        pdf.cell(0, 6, f"Generado: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}", 0, 1, 'C')

        # Save PDF
        filename = f"reports/Reporte_{report_date.strftime('%Y-%m-%d')}.pdf"
        pdf.output(filename)

        return filename

    def show_receipt_preview(self, folio, cart_items, total):
        """Show receipt preview dialog with print option"""
        receipt_text = self.generate_receipt(folio, cart_items, total)

        # Create receipt preview dialog
        preview_dialog = tk.Toplevel(self.root)
        preview_dialog.title(f"Vista Previa de Ticket - {folio}")
        preview_dialog.geometry("600x700")
        preview_dialog.transient(self.root)
        preview_dialog.grab_set()

        ttk.Label(preview_dialog, text="TICKET DE COMPRA",
                 font=('Arial', 14, 'bold')).pack(pady=10)

        # Text widget with receipt
        text_frame = ttk.Frame(preview_dialog)
        text_frame.pack(pady=10, padx=20, fill='both', expand=True)

        # Scrollbar
        scrollbar = ttk.Scrollbar(text_frame)
        scrollbar.pack(side='right', fill='y')

        # Text widget with monospace font for proper alignment
        receipt_text_widget = tk.Text(text_frame, font=('Arial', 6),
                                      wrap='none', yscrollcommand=scrollbar.set)
        receipt_text_widget.insert('1.0', receipt_text)
        receipt_text_widget.config(state='disabled')  # Make read-only
        receipt_text_widget.pack(side='left', fill='both', expand=True)

        scrollbar.config(command=receipt_text_widget.yview)

        # Buttons frame
        button_frame = ttk.Frame(preview_dialog)
        button_frame.pack(pady=15)

        def print_receipt():
            """Save receipt as PDF"""
            try:
                import os
                import subprocess

                # Show warning if not using Desktop folder (first time only)
                if not hasattr(self, '_folder_warning_shown'):
                    self._folder_warning_shown = True
                    if not self.using_desktop_folder:
                        messagebox.showwarning(
                            "Ubicación de Recibos",
                            f"NOTA: Los recibos se están guardando en:\n\n"
                            f"{os.path.abspath(self.receipts_dir)}\n\n"
                            f"No se pudo acceder a la carpeta del Escritorio.\n"
                            f"Los recibos estarán en la carpeta del programa."
                        )

                # Generate PDF filename
                pdf_filename = os.path.join(self.receipts_dir, f"ticket_{folio}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf")

                # Generate PDF
                self.generate_receipt_pdf(folio, cart_items, total, pdf_filename)

                # Verify file was created
                if not os.path.exists(pdf_filename):
                    raise FileNotFoundError(f"PDF file was not created: {pdf_filename}")

                # Get user-friendly location description
                if self.using_desktop_folder:
                    location_desc = "Escritorio\\recibos"
                else:
                    location_desc = "Carpeta del programa\\receipts"

                messagebox.showinfo("Éxito",
                                  f"Ticket PDF guardado exitosamente!\n\n"
                                  f"Ubicación: {location_desc}\n"
                                  f"Ruta completa: {os.path.abspath(self.receipts_dir)}\n"
                                  f"Archivo: {os.path.basename(pdf_filename)}\n\n"
                                  f"Para imprimir, abra el archivo PDF.")

                # Ask if user wants to open the folder
                result = messagebox.askyesno(
                    "Abrir Carpeta",
                    "¿Desea abrir la carpeta de recibos?"
                )
                if result:
                    # Open folder in Windows Explorer
                    subprocess.Popen(f'explorer /select,"{os.path.abspath(pdf_filename)}"')

                preview_dialog.destroy()
            except Exception as e:
                messagebox.showerror("Error", f"No se pudo guardar el ticket PDF:\n{str(e)}")

        def copy_to_clipboard():
            """Copy receipt to clipboard"""
            self.root.clipboard_clear()
            self.root.clipboard_append(receipt_text)
            messagebox.showinfo("Copiado", "Ticket copiado al portapapeles")

        ttk.Button(button_frame, text="Guardar PDF",
                  command=print_receipt).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Copiar al Portapapeles",
                  command=copy_to_clipboard).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Cerrar",
                  command=preview_dialog.destroy).pack(side='left', padx=5)

    def checkout(self):
        """Process checkout with receipt generation"""
        if not self.cart:
            messagebox.showwarning("Carrito Vacío", "El carrito está vacío!")
            return

        # Calculate total
        total = sum(item['price'] * item['quantity'] for item in self.cart)

        # Get next folio number
        folio = self.db.get_next_folio()

        # Create a copy of cart items for receipt (before clearing)
        cart_items_copy = self.cart.copy()

        # Process each item
        try:
            for item in self.cart:
                # Get current product
                conn = sqlite3.connect(self.db.db_name)
                cursor = conn.cursor()
                cursor.execute('SELECT quantity FROM products WHERE id = ?', (item['id'],))
                current_qty = cursor.fetchone()[0]
                conn.close()

                # Update quantity
                new_qty = current_qty - item['quantity']
                self.db.update_quantity(item['id'], new_qty)

                # Record sale with folio
                item_total = item['price'] * item['quantity']
                self.db.record_sale(folio, item['id'], item['quantity'], item_total)

            # Show receipt preview
            self.show_receipt_preview(folio, cart_items_copy, total)

            # Show success message
            messagebox.showinfo("Venta Completada",
                              f"Venta procesada exitosamente!\n\n"
                              f"Folio: {folio}\n"
                              f"Total: ${total:.1f}")

            # Clear cart and refresh inventory
            self.clear_cart()
            self.refresh_inventory()

        except Exception as e:
            messagebox.showerror("Error",
                               f"Error al procesar la venta:\n{str(e)}\n\n"
                               f"Por favor, verifique el inventario y contacte al administrador.")
    
    def refresh_inventory(self):
        """Refresh inventory display"""
        self.inv_tree.delete(*self.inv_tree.get_children())

        products = self.db.get_all_products()
        for product in products:
            # Format prices to 1 decimal place for display
            product_id, barcode, product_barcode, name, cost, price, quantity, category, brand = product
            formatted = (product_id, barcode, product_barcode, name, f"{cost:.1f}", f"{price:.1f}", quantity, category, brand)

            # Highlight out-of-stock items in dark red
            if quantity == 0:
                self.inv_tree.insert('', 'end', values=formatted, tags=('out_of_stock',))
            else:
                self.inv_tree.insert('', 'end', values=formatted)

        # Refresh filter dropdowns
        self.refresh_filter_dropdowns()

    def refresh_filter_dropdowns(self):
        """Refresh the category and brand filter dropdowns"""
        # Get all categories
        categories = self.db.get_all_categories()

        # Update category filter
        self.category_filter['values'] = [''] + categories
        if not self.category_filter.get() or self.category_filter.get() not in categories:
            self.category_filter.set('')

        # Update brand filter based on selected category
        selected_category = self.category_filter.get().strip()
        if selected_category:
            brands = self.db.get_brands_by_category(selected_category)
        else:
            brands = self.db.get_all_brands()

        self.brand_filter['values'] = [''] + brands
        if not self.brand_filter.get() or self.brand_filter.get() not in brands:
            self.brand_filter.set('')

    def on_category_changed(self, event=None):
        """Handle category dropdown selection change to update brand filter"""
        selected_category = self.category_filter.get().strip()

        # Get current brand selection
        current_brand = self.brand_filter.get()

        if selected_category:
            # Get brands for the selected category only
            brands = self.db.get_brands_by_category(selected_category)

            # Update brand dropdown with filtered brands
            self.brand_filter['values'] = [''] + brands

            # Clear brand selection if current brand not in filtered list
            if current_brand not in brands:
                self.brand_filter.set('')
        else:
            # No category selected - show all brands
            brands = self.db.get_all_brands()
            self.brand_filter['values'] = [''] + brands
            # Keep current brand selection if it's still valid
            if current_brand not in brands:
                self.brand_filter.set('')

    def apply_filters(self):
        """Apply category, brand, and out-of-stock filters to inventory display"""
        category = self.category_filter.get().strip()
        brand = self.brand_filter.get().strip()
        out_of_stock = self.out_of_stock_var.get()

        # Clear current display
        self.inv_tree.delete(*self.inv_tree.get_children())

        # Get filtered products
        if category or brand or out_of_stock:
            products = self.db.get_products_by_filters(
                category=category if category else None,
                brand=brand if brand else None,
                out_of_stock=out_of_stock
            )
        else:
            products = self.db.get_all_products()

        # Display filtered products
        for product in products:
            # Format prices to 1 decimal place for display
            product_id, barcode, product_barcode, name, cost, price, quantity, category, brand = product
            formatted = (product_id, barcode, product_barcode, name, f"{cost:.1f}", f"{price:.1f}", quantity, category, brand)

            # Highlight out-of-stock items in dark red
            if quantity == 0:
                self.inv_tree.insert('', 'end', values=formatted, tags=('out_of_stock',))
            else:
                self.inv_tree.insert('', 'end', values=formatted)

    def clear_filters(self):
        """Clear all filters and show all products"""
        self.category_filter.set('')
        self.brand_filter.set('')
        self.out_of_stock_var.set(False)
        self.refresh_inventory()

    def search_product(self):
        """Search for a product by Clave or Código de barras with partial matching"""
        search_term = self.search_entry.get().strip()

        # If no search term, apply filters instead
        if not search_term:
            self.apply_filters()
            return

        # Clear current inventory display
        self.inv_tree.delete(*self.inv_tree.get_children())

        # Collect all matches from different search methods
        all_products = []

        # 1. Try exact Código de barras match
        product = self.db.get_product_by_product_barcode(search_term)
        if product:
            all_products.append(product)

        # 2. Try exact Clave match
        product = self.db.get_product_by_barcode(search_term)
        if product and product not in all_products:
            all_products.append(product)

        # 3. Try partial Clave match
        products = self.db.search_products_by_clave_partial(search_term)
        for p in products:
            if p not in all_products:
                all_products.append(p)

        # 4. Try partial Código de barras match
        products = self.db.search_products_by_barcode_partial(search_term)
        for p in products:
            if p not in all_products:
                all_products.append(p)

        if all_products:
            # Display ALL matching products in the tree
            for product in all_products:
                product_id, barcode, product_barcode, name, cost, price, quantity, category, brand = product
                formatted = (product_id, barcode, product_barcode, name, f"{cost:.1f}", f"{price:.1f}", quantity, category, brand)

                # Highlight out-of-stock items in dark red
                if quantity == 0:
                    self.inv_tree.insert('', 'end', values=formatted, tags=('out_of_stock',))
                else:
                    self.inv_tree.insert('', 'end', values=formatted)

            # Select the first item
            items = self.inv_tree.get_children()
            if items:
                self.inv_tree.selection_set(items[0])
                self.inv_tree.focus(items[0])

            # Show how many products were found
            if len(all_products) == 1:
                messagebox.showinfo("Producto Encontrado",
                                  f"1 producto encontrado")
            else:
                messagebox.showinfo("Productos Encontrados",
                                  f"{len(all_products)} productos encontrados para '{search_term}'")
        else:
            messagebox.showinfo("No Encontrado",
                              f"No se encontró ningún producto con: '{search_term}'\n"
                              f"(Búsqueda exacta y parcial en Clave y Código de barras)")
            # Refresh to show all products again
            self.refresh_inventory()

    def delete_selected_product(self):
        """Delete the selected product from inventory"""
        selection = self.inv_tree.selection()
        if not selection:
            messagebox.showwarning("Sin Selección", "Por favor seleccione un producto para eliminar")
            return

        # Get selected item values
        item_id = selection[0]
        values = self.inv_tree.item(item_id, 'values')

        if not values:
            return

        product_id, barcode, product_barcode, name, cost, price, quantity, category, brand = values

        # Confirm deletion
        result = messagebox.askyesno("Confirmar Eliminación",
                                     f"¿Está seguro de que desea eliminar este producto?\n\n"
                                     f"Producto: {name}\n"
                                     f"Código: {barcode}\n"
                                     f"Cantidad: {quantity}\n\n"
                                     f"Esta acción no se puede deshacer.")

        if result:
            if self.db.delete_product(int(product_id)):
                messagebox.showinfo("Eliminado",
                                  f"Producto '{name}' eliminado exitosamente del inventario")
                self.refresh_inventory()
            else:
                messagebox.showerror("Error",
                                   "No se pudo eliminar el producto.\n"
                                   "Puede que tenga ventas asociadas.")

    def import_from_xlsx(self):
        """Import products from XLSX file"""
        # Open file dialog
        file_path = filedialog.askopenfilename(
            title="Seleccionar archivo XLSX",
            filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")]
        )

        if not file_path:
            return

        try:
            # Load workbook
            workbook = load_workbook(file_path, data_only=True)  # ✅ Returns calculated values
            sheet = workbook.active

            # Validate headers (assuming first row contains headers)
            headers = [cell.value for cell in sheet[1]]

            # Expected columns: CLAVE, DESCRIPCION, COSTO, P/VENTA, CANTIDAD, CATEGORIA (optional), MARCA (optional), CODIGO DE BARRAS (optional)
            # Map to our database fields: barcode, name, cost, price, quantity, category, brand, product_barcode

            imported_count = 0
            updated_count = 0
            error_count = 0
            errors = []

            # Process each row (skip header row)
            for row_idx, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
                try:
                    if not row or all(cell is None for cell in row):
                        continue  # Skip empty rows

                    # Extract data based on column positions
                    clave = str(row[0]).strip() if row[0] else None
                    descripcion = str(row[1]).strip() if row[1] else None
                    costo_str = str(row[2]).strip() if row[2] else "0"
                    precio_str = str(row[3]).strip() if row[3] else None
                    cantidad_str = str(row[4]).strip() if row[4] else "0"
                    categoria = str(row[5]).strip() if len(row) > 5 and row[5] else "General"
                    marca = str(row[6]).strip() if len(row) > 6 and row[6] else "General"
                    codigo_barras = str(row[7]).strip() if len(row) > 7 and row[7] else ""

                    # Validate required fields
                    if not clave or not descripcion or not precio_str:
                        errors.append(f"Fila {row_idx}: Faltan campos requeridos (CLAVE, DESCRIPCION, P/VENTA)")
                        error_count += 1
                        continue

                    # Parse numeric values
                    try:
                        # Clean currency symbols and convert
                        costo = round_price(costo_str.replace('$', '').replace(',', '').strip())
                        precio = round_price(precio_str.replace('$', '').replace(',', '').strip())
                        cantidad = int(float(cantidad_str))
                    except (ValueError, AttributeError):
                        errors.append(f"Fila {row_idx}: Valores numéricos inválidos")
                        error_count += 1
                        continue

                    # Validate values
                    if costo < 0 or precio <= 0 or cantidad < 0:
                        errors.append(f"Fila {row_idx}: Valores fuera de rango")
                        error_count += 1
                        continue

                    # Check if product exists
                    existing_product = self.db.get_product_by_barcode(clave)

                    if existing_product:
                        # Update existing product
                        product_id = existing_product[0]
                        if self.db.update_product(product_id, clave, descripcion, precio, cantidad, categoria, costo, marca, codigo_barras):
                            updated_count += 1
                        else:
                            errors.append(f"Fila {row_idx}: Error al actualizar producto '{descripcion}'")
                            error_count += 1
                    else:
                        # Add new product
                        if self.db.add_product(clave, descripcion, precio, cantidad, categoria, costo, marca, codigo_barras):
                            imported_count += 1
                        else:
                            errors.append(f"Fila {row_idx}: Error al importar producto '{descripcion}'")
                            error_count += 1

                except Exception as e:
                    errors.append(f"Fila {row_idx}: {str(e)}")
                    error_count += 1

            workbook.close()

            # Refresh inventory display
            self.refresh_inventory()

            # Create error log file if too many errors
            log_file_path = None
            if error_count > 10:
                try:
                    # Create error_logs folder if it doesn't exist
                    log_folder = "error_logs"
                    if not os.path.exists(log_folder):
                        os.makedirs(log_folder)

                    # Generate timestamped filename
                    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
                    log_file_path = os.path.join(log_folder, f"importing_errors_{timestamp}.txt")

                    # Write detailed error log
                    with open(log_file_path, 'w', encoding='utf-8') as log_file:
                        log_file.write("=" * 60 + "\n")
                        log_file.write("XLSX Import Error Log\n")
                        log_file.write("=" * 60 + "\n")
                        log_file.write(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                        log_file.write(f"File: {file_path}\n\n")

                        log_file.write("Summary:\n")
                        log_file.write(f"- Products imported: {imported_count}\n")
                        log_file.write(f"- Products updated: {updated_count}\n")
                        log_file.write(f"- Errors encountered: {error_count}\n\n")

                        log_file.write("=" * 60 + "\n")
                        log_file.write("Detailed Errors:\n")
                        log_file.write("=" * 60 + "\n")
                        for error in errors:
                            log_file.write(f"{error}\n")
                except Exception as log_error:
                    # If logging fails, continue anyway
                    pass

            # Show summary
            summary = f"Importación completada:\n\n"
            summary += f"• Productos nuevos: {imported_count}\n"
            summary += f"• Productos actualizados: {updated_count}\n"
            summary += f"• Errores: {error_count}"

            if errors and len(errors) <= 10:
                summary += f"\n\nPrimeros errores:\n" + "\n".join(errors[:10])
            elif errors and log_file_path:
                summary += f"\n\nSe encontraron {len(errors)} errores.\n"
                summary += f"Archivo de log creado:\n{log_file_path}"
            elif errors:
                summary += f"\n\nSe encontraron {len(errors)} errores. Revise el formato del archivo."

            messagebox.showinfo("Importación Completada", summary)

        except Exception as e:
            messagebox.showerror("Error de Importación",
                               f"No se pudo importar el archivo:\n{str(e)}\n\n"
                               f"Verifique que el archivo tenga el formato correcto:\n"
                               f"CLAVE | DESCRIPCION | COSTO | P/VENTA | CANTIDAD | CATEGORIA (opcional) | MARCA (opcional) | CODIGO DE BARRAS (opcional)")

    def clear_database(self):
        """Clear all data from database with multi-step confirmation"""
        # First confirmation - Warning
        result1 = messagebox.askokcancel(
            "⚠️ ADVERTENCIA - Limpiar Base de Datos",
            "Esta acción eliminará TODOS los datos:\n\n"
            "• Todos los productos del inventario\n"
            "• Todo el historial de ventas\n"
            "• Reiniciará el contador de folios\n\n"
            "Esta operación NO se puede deshacer.\n\n"
            "¿Desea continuar?",
            icon='warning'
        )

        if not result1:
            return

        # Second confirmation - Type confirmation
        confirmation_dialog = tk.Toplevel(self.root)
        confirmation_dialog.title("Confirmar Limpieza de Base de Datos")
        confirmation_dialog.geometry("450x250")
        confirmation_dialog.transient(self.root)
        confirmation_dialog.grab_set()

        ttk.Label(confirmation_dialog,
                 text="⚠️ CONFIRMACIÓN FINAL",
                 font=('Arial', 14, 'bold'),
                 foreground='red').pack(pady=15)

        ttk.Label(confirmation_dialog,
                 text="Para confirmar la eliminación de TODOS los datos,\n"
                      "escriba la palabra: ELIMINAR",
                 font=('Arial', 10)).pack(pady=10)

        entry_frame = ttk.Frame(confirmation_dialog)
        entry_frame.pack(pady=10)

        ttk.Label(entry_frame, text="Escriba ELIMINAR:", font=('Arial', 10, 'bold')).pack()
        confirmation_entry = ttk.Entry(entry_frame, font=('Arial', 12), width=20)
        confirmation_entry.pack(pady=5)
        confirmation_entry.focus()

        confirmed = {'value': False}

        def confirm_clear():
            if confirmation_entry.get().strip().upper() == "ELIMINAR":
                confirmed['value'] = True
                confirmation_dialog.destroy()
            else:
                messagebox.showerror("Error", "Texto incorrecto. La base de datos NO fue eliminada.")
                confirmation_entry.delete(0, tk.END)
                confirmation_entry.focus()

        def cancel_clear():
            confirmed['value'] = False
            confirmation_dialog.destroy()

        button_frame = ttk.Frame(confirmation_dialog)
        button_frame.pack(pady=20)

        ttk.Button(button_frame, text="Confirmar Eliminación",
                  command=confirm_clear).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Cancelar",
                  command=cancel_clear).pack(side='left', padx=5)

        confirmation_entry.bind('<Return>', lambda e: confirm_clear())

        # Wait for dialog to close
        self.root.wait_window(confirmation_dialog)

        if not confirmed['value']:
            messagebox.showinfo("Cancelado", "Operación cancelada. No se eliminó ningún dato.")
            return

        # Perform the database clear
        try:
            if self.db.clear_all_data():
                # Clear the cart
                self.cart = []
                self.update_cart_display()

                # Refresh inventory
                self.refresh_inventory()

                messagebox.showinfo("Base de Datos Limpiada",
                                  "La base de datos ha sido limpiada exitosamente.\n\n"
                                  "• Todos los productos eliminados\n"
                                  "• Todo el historial de ventas eliminado\n"
                                  "• Contador de folios reiniciado")
            else:
                messagebox.showerror("Error",
                                   "No se pudo limpiar la base de datos.\n"
                                   "Contacte al administrador del sistema.")
        except Exception as e:
            messagebox.showerror("Error",
                               f"Error al limpiar la base de datos:\n{str(e)}")

    def increment_inventory_quantity(self, product):
        """Helper method to increment product quantity in inventory"""
        product_id, barcode_val, product_barcode_val, name, cost, price, quantity, category, brand = product

        # Use the Clave (internal code) for updating
        if self.db.increment_product_quantity(barcode_val, 1):
            new_quantity = quantity + 1
            messagebox.showinfo("Inventario Actualizado",
                              f"Nombre: {name}\n"
                              f"Cantidad anterior: {quantity}\n"
                              f"Cantidad nueva: {new_quantity}\n"
                              f"Precio: ${price:.1f}\n"
                              f"Categoría: {category}\n"
                              f"Marca: {brand}")
            self.refresh_inventory()
        else:
            messagebox.showerror("Error", "No se pudo actualizar el inventario!")

    def scan_product_inventory(self, event):
        """Handle barcode scan in inventory tab - Context-aware behavior with partial matching"""
        barcode = self.inv_barcode_entry.get().strip()

        if not barcode:
            return

        # 1. Try exact Código de barras match
        product = self.db.get_product_by_product_barcode(barcode)
        if product:
            self.increment_inventory_quantity(product)
            self.inv_barcode_entry.delete(0, tk.END)
            self.inv_barcode_entry.focus()
            return

        # 2. Try exact Clave match
        product = self.db.get_product_by_barcode(barcode)
        if product:
            self.increment_inventory_quantity(product)
            self.inv_barcode_entry.delete(0, tk.END)
            self.inv_barcode_entry.focus()
            return

        # 3. Try partial Clave match
        products = self.db.search_products_by_clave_partial(barcode)
        if products:
            if len(products) == 1:
                # Auto-select if only one match
                self.increment_inventory_quantity(products[0])
            else:
                # Show selection dialog for multiple matches
                self.show_product_selection_dialog(products, barcode, self.increment_inventory_quantity)
            self.inv_barcode_entry.delete(0, tk.END)
            self.inv_barcode_entry.focus()
            return

        # 4. Try partial Código de barras match
        products = self.db.search_products_by_barcode_partial(barcode)
        if products:
            if len(products) == 1:
                # Auto-select if only one match
                self.increment_inventory_quantity(products[0])
            else:
                # Show selection dialog for multiple matches
                self.show_product_selection_dialog(products, barcode, self.increment_inventory_quantity)
            self.inv_barcode_entry.delete(0, tk.END)
            self.inv_barcode_entry.focus()
            return

        # 5. Not found - prompt to create new product
        result = messagebox.askyesno("Producto No Encontrado",
                                    f"El código '{barcode}' no existe.\n\n"
                                    f"¿Desea crear un nuevo producto?")

        if result:
            self.create_new_product_dialog(barcode)

        self.inv_barcode_entry.delete(0, tk.END)
        self.inv_barcode_entry.focus()

    def create_new_product_dialog(self, barcode):
        """Create dialog to add new product with pre-filled barcode"""
        dialog = tk.Toplevel(self.root)
        dialog.title("Añadir Nuevo Producto")
        dialog.geometry("400x400")
        dialog.transient(self.root)
        dialog.grab_set()

        ttk.Label(dialog, text="Nuevo Producto",
                 font=('Arial', 14, 'bold')).pack(pady=15)

        # Form frame
        form_frame = ttk.Frame(dialog)
        form_frame.pack(pady=10, padx=20, fill='both', expand=True)

        fields = [
            ("Clave (Código Interno):", "barcode", barcode),
            ("Código de barras:", "product_barcode", ""),
            ("Nombre del Producto:", "name", ""),
            ("Costo ($):", "cost", "0"),
            ("Precio de Venta ($):", "price", ""),
            ("Cantidad:", "quantity", "1"),
            ("Categoría:", "category", "General"),
            ("Marca:", "brand", "General")
        ]

        dialog_entries = {}

        for i, (label, key, default_value) in enumerate(fields):
            ttk.Label(form_frame, text=label, font=('Arial', 10)).grid(
                row=i, column=0, sticky='e', padx=5, pady=8)
            entry = ttk.Entry(form_frame, font=('Arial', 10), width=25)
            entry.grid(row=i, column=1, padx=5, pady=8, sticky='ew')
            entry.insert(0, default_value)

            # Disable barcode field since it's pre-filled
            if key == "barcode":
                entry.config(state='readonly')

            dialog_entries[key] = entry

        form_frame.columnconfigure(1, weight=1)

        # Buttons frame
        button_frame = ttk.Frame(dialog)
        button_frame.pack(pady=15)

        def save_product():
            barcode_val = dialog_entries['barcode'].get().strip()
            product_barcode_val = dialog_entries['product_barcode'].get().strip()
            name = dialog_entries['name'].get().strip()
            cost_str = dialog_entries['cost'].get().strip() or "0"
            price_str = dialog_entries['price'].get().strip()
            quantity_str = dialog_entries['quantity'].get().strip()
            category = dialog_entries['category'].get().strip() or "General"
            brand = dialog_entries['brand'].get().strip() or "General"

            if not all([barcode_val, name, price_str, quantity_str]):
                messagebox.showerror("Error", "Por favor complete todos los campos requeridos!")
                return

            try:
                cost = float(cost_str)
                price = float(price_str)
                quantity = int(quantity_str)

                if cost < 0:
                    messagebox.showerror("Error", "El costo no puede ser negativo!")
                    return

                if price <= 0 or quantity < 0:
                    messagebox.showerror("Error", "Precio debe ser mayor a 0 y cantidad no puede ser negativa!")
                    return

            except ValueError:
                messagebox.showerror("Error", "Costo, precio o cantidad inválidos!")
                return

            if self.db.add_product(barcode_val, name, price, quantity, category, cost, brand, product_barcode_val):
                messagebox.showinfo("Éxito", f"Producto '{name}' añadido exitosamente!")
                self.refresh_inventory()
                dialog.destroy()
            else:
                messagebox.showerror("Error", "No se pudo añadir el producto. La clave puede ya existir.")

        ttk.Button(button_frame, text="Guardar", command=save_product).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Cancelar", command=dialog.destroy).pack(side='left', padx=5)

        # Focus on name field
        dialog_entries['name'].focus()

    def show_product_details(self, product):
        """Display complete product information in a dialog"""
        product_id, barcode, product_barcode, name, cost, price, quantity, category, brand = product

        details_dialog = tk.Toplevel(self.root)
        details_dialog.title("Detalles del Producto")
        details_dialog.geometry("400x400")
        details_dialog.transient(self.root)
        details_dialog.grab_set()

        ttk.Label(details_dialog, text="Información del Producto",
                 font=('Arial', 14, 'bold')).pack(pady=15)

        # Details frame
        details_frame = ttk.Frame(details_dialog)
        details_frame.pack(pady=10, padx=20, fill='both', expand=True)

        info_fields = [
            ("ID:", str(product_id)),
            ("Clave (Código Interno):", barcode),
            ("Código de barras:", product_barcode if product_barcode else "N/A"),
            ("Nombre:", name),
            ("Precio:", f"${price:.1f}"),
            ("Costo:", f"${cost:.1f}"),
            ("Cantidad en Stock:", str(quantity)),
            ("Categoría:", category),
            ("Marca:", brand),
            ("Estado:", "En Stock" if quantity > 0 else "Agotado")
        ]

        for i, (label, value) in enumerate(info_fields):
            ttk.Label(details_frame, text=label, font=('Arial', 10, 'bold')).grid(
                row=i, column=0, sticky='e', padx=5, pady=5)
            ttk.Label(details_frame, text=value, font=('Arial', 10)).grid(
                row=i, column=1, sticky='w', padx=10, pady=5)

        # Close button
        ttk.Button(details_dialog, text="Cerrar",
                  command=details_dialog.destroy).pack(pady=15)

    def schedule_daily_report(self):
        """Schedule daily report generation at 3:00 PM"""
        from datetime import datetime

        now = datetime.now()
        target_hour = 15  # 3 PM
        target_minute = 0

        # Check if it's time to generate report
        if now.hour == target_hour and now.minute == target_minute:
            # Generate report for today
            try:
                filename = self.generate_sales_report_pdf()
                if filename:
                    print(f"Daily report generated: {filename}")
            except Exception as e:
                print(f"Error generating daily report: {e}")

        # Schedule next check in 60 seconds
        self.root.after(60000, self.schedule_daily_report)  # Check every minute

# Main execution
if __name__ == "__main__":
    root = tk.Tk()
    app = POSApplication(root)
    root.mainloop()