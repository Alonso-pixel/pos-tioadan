#TODO: Role-based access control to database
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
from datetime import datetime
from fpdf import FPDF
from openpyxl import load_workbook
import os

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
                category TEXT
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
    
    def add_product(self, barcode, name, price, quantity, category="General", cost=0):
        """Add a new product to inventory"""
        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO products (barcode, name, price, quantity, category, cost)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (barcode, name, price, quantity, category, cost))
            conn.commit()
            conn.close()
            return True
        except sqlite3.IntegrityError:
            return False
    
    def get_product_by_barcode(self, barcode):
        """Retrieve product by barcode with columns in correct order"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        # Explicitly specify column order
        cursor.execute('''
            SELECT id, barcode, name, cost, price, quantity, category
            FROM products 
            WHERE barcode = ?
        ''', (barcode,))
        product = cursor.fetchone()
        conn.close()
        return product
    
    def get_all_products(self):
        """Get all products with columns in correct display order"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        # Explicitly specify column order to match TreeView display
        cursor.execute('''
            SELECT id, barcode, name, cost, price, quantity, category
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

    def update_product(self, product_id, barcode, name, price, quantity, category, cost=0):
        """Update all product fields"""
        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE products
                SET barcode = ?, name = ?, price = ?, quantity = ?, category = ?, cost = ?
                WHERE id = ?
            ''', (barcode, name, price, quantity, category, cost, product_id))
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


# POS Application
class POSApplication:
    def __init__(self, root):
        self.root = root
        self.root.title("Punto de venta Refaccionaria Pame")
        self.root.geometry("900x600")
        
        self.db = Database()
        self.cart = []
        
        # Create notebook for tabs
        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill='both', expand=True, padx=10, pady=10)
        
        # Create tabs
        self.create_pos_tab()
        self.create_inventory_tab()
        self.create_last_receipt_tab()
    
    def create_pos_tab(self):
        """Create Point of Sale tab"""
        pos_frame = ttk.Frame(self.notebook)
        self.notebook.add(pos_frame, text="Point of Sale")
        
        # Barcode scanner input
        input_frame = ttk.Frame(pos_frame)
        input_frame.pack(pady=10, padx=10, fill='x')
        
        ttk.Label(input_frame, text="Escanéa el código de barras:", font=('Arial', 12)).pack(side='left', padx=5)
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
        columns = ('Producto', 'Precio', 'Cantidad')
        self.cart_tree = ttk.Treeview(cart_frame, columns=columns, show='headings', height=15)

        for col in columns:
            self.cart_tree.heading(col, text=col)
            self.cart_tree.column(col, width=150)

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
        self.notebook.add(inv_frame, text="Inventory Dashboard")

        ttk.Label(inv_frame, text="Inventory Dashboard",
                 font=('Arial', 14, 'bold')).pack(pady=10)

        # Barcode scanner input for inventory management
        inv_input_frame = ttk.Frame(inv_frame)
        inv_input_frame.pack(pady=10, padx=10, fill='x')

        ttk.Label(inv_input_frame, text="Escanéa código de barras:", font=('Arial', 11)).pack(side='left', padx=5)
        self.inv_barcode_entry = ttk.Entry(inv_input_frame, font=('Arial', 11), width=30)
        self.inv_barcode_entry.pack(side='left', padx=5)
        self.inv_barcode_entry.bind('<Return>', self.scan_product_inventory)

        ttk.Button(inv_input_frame, text="Procesar",
                  command=lambda: self.scan_product_inventory(None)).pack(side='left', padx=5)

        # Search frame
        search_frame = ttk.Frame(inv_frame)
        search_frame.pack(pady=10, padx=10, fill='x')

        ttk.Label(search_frame, text="Buscar por Clave:", font=('Arial', 11)).pack(side='left', padx=5)
        self.search_entry = ttk.Entry(search_frame, font=('Arial', 11), width=30)
        self.search_entry.pack(side='left', padx=5)
        self.search_entry.bind('<Return>', lambda _: self.search_product())

        ttk.Button(search_frame, text="Buscar",
                  command=self.search_product).pack(side='left', padx=5)
        ttk.Button(search_frame, text="Mostrar Todos",
                  command=self.refresh_inventory).pack(side='left', padx=5)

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
        columns = ('ID', 'Clave', 'Descripción', 'Costo', 'Precio de venta', 'Cantidad', 'Categoría')
        self.inv_tree = ttk.Treeview(inv_frame, columns=columns, show='headings', height=20)

        for col in columns:
            self.inv_tree.heading(col, text=col)
            if col == 'Producto':
                self.inv_tree.column(col, width=200)
            else:
                self.inv_tree.column(col, width=100)

        self.inv_tree.pack(fill='both', expand=True, padx=10, pady=10)

        # Bind double-click to edit product
        self.inv_tree.bind('<Double-1>', lambda e: self.edit_product_full())

        self.refresh_inventory()

    def create_last_receipt_tab(self):
        """Create Last Receipt tab for viewing and printing the last sale"""
        receipt_frame = ttk.Frame(self.notebook)
        self.notebook.add(receipt_frame, text="Último Ticket")

        ttk.Label(receipt_frame, text="Último Ticket de Venta",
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

    def scan_product(self, event):
        """Handle barcode scan in POS tab - Add to cart directly"""
        barcode = self.barcode_entry.get().strip()

        if not barcode:
            return

        product = self.db.get_product_by_barcode(barcode)

        if product:
            product_id, barcode_val, name, cost, price, quantity, category = product

            # Add to cart if in stock (no dialogs/popups)
            if quantity > 0:
                self.cart.append({
                    'id': product_id,
                    'name': name,
                    'price': price,
                    'quantity': 1
                })
                self.update_cart_display()
            else:
                messagebox.showwarning("Agotado", f"'{name}' está agotado!")
        else:
            messagebox.showerror("Error", f"Producto con código '{barcode}' no encontrado!")

        self.barcode_entry.delete(0, tk.END)
        self.barcode_entry.focus()
    
    def update_cart_display(self):
        """Update cart tree view"""
        self.cart_tree.delete(*self.cart_tree.get_children())
        
        total = 0
        for item in self.cart:
            subtotal = item['price'] * item['quantity']
            total += subtotal
            self.cart_tree.insert('', 'end', values=(
                item['name'],
                f"${item['price']:.2f}",
                item['quantity'],
                f"${subtotal:.2f}"
            ))
        
        self.total_label.config(text=f"Total: ${total:.2f}")
    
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
        dialog.title("Editar Cantidad")
        dialog.geometry("350x200")
        dialog.transient(self.root)
        dialog.grab_set()

        ttk.Label(dialog, text="Editar Cantidad del Producto",
                 font=('Arial', 12, 'bold')).pack(pady=15)

        # Product info
        info_frame = ttk.Frame(dialog)
        info_frame.pack(pady=10)

        ttk.Label(info_frame, text=f"Producto: {cart_item['name']}",
                 font=('Arial', 10)).pack()
        ttk.Label(info_frame, text=f"Precio: ${cart_item['price']:.2f}",
                 font=('Arial', 10)).pack()
        ttk.Label(info_frame, text=f"Cantidad actual: {cart_item['quantity']}",
                 font=('Arial', 10)).pack(pady=5)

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
                new_qty = int(qty_entry.get().strip())
                if new_qty <= 0:
                    messagebox.showerror("Error", "La cantidad debe ser mayor a 0")
                    return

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

                # Update cart
                self.cart[item_index]['quantity'] = new_qty
                self.update_cart_display()
                dialog.destroy()

            except ValueError:
                messagebox.showerror("Error", "Ingrese un número válido")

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

        product_id, barcode, name, cost, price, quantity, category = values

        # Create edit dialog
        dialog = tk.Toplevel(self.root)
        dialog.title("Editar Producto")
        dialog.geometry("450x450")
        dialog.transient(self.root)
        dialog.grab_set()

        ttk.Label(dialog, text="Editar Información del Producto",
                 font=('Arial', 14, 'bold')).pack(pady=15)

        # Form frame
        form_frame = ttk.Frame(dialog)
        form_frame.pack(pady=10, padx=20, fill='both', expand=True)

        fields = [
            ("Código de Barras:", "barcode", str(barcode)),
            ("Nombre del Producto:", "name", str(name)),
            ("Costo ($):", "cost", str(cost)),
            ("Precio de Venta ($):", "price", str(price)),
            ("Cantidad:", "quantity", str(quantity)),
            ("Categoría:", "category", str(category))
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
            new_name = entries['name'].get().strip()
            new_cost_str = entries['cost'].get().strip() or "0"
            new_price_str = entries['price'].get().strip()
            new_quantity_str = entries['quantity'].get().strip()
            new_category = entries['category'].get().strip() or "General"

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
            if self.db.update_product(int(product_id), new_barcode, new_name, new_price, new_quantity, new_category, new_cost):
                messagebox.showinfo("Actualizado",
                                  f"Producto '{new_name}' actualizado exitosamente")
                self.refresh_inventory()
                dialog.destroy()
            else:
                messagebox.showerror("Error",
                                   "No se pudo actualizar el producto.\n"
                                   "El código de barras puede ya existir en otro producto.")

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

        messagebox.showinfo("Cargado", f"Ticket {last_sale['folio']} cargado exitosamente")

    def print_last_receipt(self):
        """Save/print the currently displayed receipt as PDF"""
        if not self.current_receipt_content:
            messagebox.showwarning("Sin Ticket", "No hay ningún ticket cargado para imprimir.")
            return

        try:
            import os
            if not os.path.exists('receipts'):
                os.makedirs('receipts')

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
            pdf_filename = f"receipts/ticket_{folio}_reprint_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"

            # Generate PDF
            self.generate_receipt_pdf(folio, cart_items, total, pdf_filename)

            messagebox.showinfo("Guardado",
                              f"Ticket PDF guardado exitosamente!\n\n"
                              f"Archivo: {pdf_filename}\n\n"
                              f"Para imprimir, abra el archivo PDF.")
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
        # receipt_lines.append("=" * 12)
        receipt_lines.append("TIO ADAN - PUNTO DE VENTA")
        # receipt_lines.append("=" * 12)
        receipt_lines.append("Calle Principal #123")
        receipt_lines.append("Centro, Ciudad, CP 12345")
        receipt_lines.append("Tel: (123) 456-7890")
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
            receipt_lines.append(f"Precio: ${price:.2f}")

        # Total
        receipt_lines.append(f"TOTAL: ${total:.2f}")
        receipt_lines.append("")

        # Footer
        # receipt_lines.append("=" * 12)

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
        add_left_text('TIO ADAN - POS', 8)
        add_left_text('=' * 32, 8)
        add_left_text('Calle Principal #123', 8)
        add_left_text('Centro, CP 12345', 8)
        add_left_text('Tel: (123) 456-7890', 8)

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
            add_left_text(f'Precio: ${price:.2f}', 10)
            pdf.ln(0.5)

        # Total
        pdf.ln(1)
        add_left_text('=' * 32, 8)
        add_left_text(f'TOTAL: ${total:.2f}', 10)
        add_left_text('=' * 32, 8)

        # Footer
        pdf.ln(1)
        add_left_text('Gracias por su compra!', 8)

        # Save PDF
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
                # Create receipts folder if it doesn't exist
                import os
                if not os.path.exists('receipts'):
                    os.makedirs('receipts')

                # Generate PDF filename
                pdf_filename = f"receipts/ticket_{folio}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"

                # Generate PDF
                self.generate_receipt_pdf(folio, cart_items, total, pdf_filename)

                messagebox.showinfo("Éxito",
                                  f"Ticket PDF guardado exitosamente!\n\n"
                                  f"Archivo: {pdf_filename}\n\n"
                                  f"Para imprimir, abra el archivo PDF.")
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
                              f"Total: ${total:.2f}")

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
            self.inv_tree.insert('', 'end', values=product)

    def search_product(self):
        """Search for a product by Clave (barcode) and display in inventory tree"""
        search_term = self.search_entry.get().strip()

        if not search_term:
            messagebox.showwarning("Búsqueda Vacía", "Por favor ingrese una Clave para buscar")
            return

        # Clear current inventory display
        self.inv_tree.delete(*self.inv_tree.get_children())

        # Search for product
        product = self.db.get_product_by_barcode(search_term)

        if product:
            # Display the found product
            self.inv_tree.insert('', 'end', values=product)

            # Select the item
            items = self.inv_tree.get_children()
            if items:
                self.inv_tree.selection_set(items[0])
                self.inv_tree.focus(items[0])
        else:
            messagebox.showinfo("No Encontrado",
                              f"No se encontró ningún producto con la Clave: '{search_term}'")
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

        product_id, barcode, name, cost, price, quantity, category = values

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

            # Expected columns: CLAVE, DESCRIPCION, COSTO, P/VENTA, CANTIDAD
            # Map to our database fields: barcode, name, cost, price, quantity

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

                    # Validate required fields
                    if not clave or not descripcion or not precio_str:
                        errors.append(f"Fila {row_idx}: Faltan campos requeridos (CLAVE, DESCRIPCION, P/VENTA)")
                        error_count += 1
                        continue

                    # Parse numeric values
                    try:
                        # Clean currency symbols and convert
                        costo = float(costo_str.replace('$', '').replace(',', '').strip())
                        precio = float(precio_str.replace('$', '').replace(',', '').strip())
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
                        if self.db.update_product(product_id, clave, descripcion, precio, cantidad, "General", costo):
                            updated_count += 1
                        else:
                            errors.append(f"Fila {row_idx}: Error al actualizar producto '{descripcion}'")
                            error_count += 1
                    else:
                        # Add new product
                        if self.db.add_product(clave, descripcion, precio, cantidad, "General", costo):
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
                               f"CLAVE | DESCRIPCION | COSTO | P/VENTA | CANTIDAD")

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

    def scan_product_inventory(self, event):
        """Handle barcode scan in inventory tab - Context-aware behavior"""
        barcode = self.inv_barcode_entry.get().strip()

        if not barcode:
            return

        # Check if product exists
        product = self.db.get_product_by_barcode(barcode)

        if product:
            # Product exists - increment quantity by 1
            product_id, barcode_val, name, cost, price, quantity, category = product

            if self.db.increment_product_quantity(barcode, 1):
                new_quantity = quantity + 1
                messagebox.showinfo("Inventario Actualizado",
                                  f"Producto: {name}\n"
                                  f"Cantidad anterior: {quantity}\n"
                                  f"Cantidad nueva: {new_quantity}\n"
                                  f"Precio: ${price:.2f}\n"
                                  f"Categoría: {category}")
                self.refresh_inventory()
            else:
                messagebox.showerror("Error", "No se pudo actualizar el inventario!")
        else:
            # Product doesn't exist - prompt to create new product
            result = messagebox.askyesno("Producto No Encontrado",
                                        f"El código de barras '{barcode}' no existe.\n\n"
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
            ("Código de Barras:", "barcode", barcode),
            ("Nombre del Producto:", "name", ""),
            ("Costo ($):", "cost", "0"),
            ("Precio de Venta ($):", "price", ""),
            ("Cantidad:", "quantity", "1"),
            ("Categoría:", "category", "General")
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
            name = dialog_entries['name'].get().strip()
            cost_str = dialog_entries['cost'].get().strip() or "0"
            price_str = dialog_entries['price'].get().strip()
            quantity_str = dialog_entries['quantity'].get().strip()
            category = dialog_entries['category'].get().strip() or "General"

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

            if self.db.add_product(barcode_val, name, price, quantity, category, cost):
                messagebox.showinfo("Éxito", f"Producto '{name}' añadido exitosamente!")
                self.refresh_inventory()
                dialog.destroy()
            else:
                messagebox.showerror("Error", "No se pudo añadir el producto. El código de barras puede ya existir.")

        ttk.Button(button_frame, text="Guardar", command=save_product).pack(side='left', padx=5)
        ttk.Button(button_frame, text="Cancelar", command=dialog.destroy).pack(side='left', padx=5)

        # Focus on name field
        dialog_entries['name'].focus()

    def show_product_details(self, product):
        """Display complete product information in a dialog"""
        product_id, barcode, name, cost, price, quantity, category = product

        details_dialog = tk.Toplevel(self.root)
        details_dialog.title("Detalles del Producto")
        details_dialog.geometry("400x300")
        details_dialog.transient(self.root)
        details_dialog.grab_set()

        ttk.Label(details_dialog, text="Información del Producto",
                 font=('Arial', 14, 'bold')).pack(pady=15)

        # Details frame
        details_frame = ttk.Frame(details_dialog)
        details_frame.pack(pady=10, padx=20, fill='both', expand=True)

        info_fields = [
            ("ID:", str(product_id)),
            ("Código de Barras:", barcode),
            ("Nombre:", name),
            ("Precio:", f"${price:.2f}"),
            ("Costo:", f"${cost:.2f}"),
            ("Cantidad en Stock:", str(quantity)),
            ("Categoría:", category),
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

# Main execution
if __name__ == "__main__":
    root = tk.Tk()
    app = POSApplication(root)
    root.mainloop()