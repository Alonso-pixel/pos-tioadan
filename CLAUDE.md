# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a Point of Sale (POS) system with inventory management built using Python's tkinter for the GUI and SQLite for data persistence. The application is a single-file monolithic design (`pos_app.py`) suitable for small retail operations.

## Running the Application

```bash
python pos_app.py
```

Requirements: Python 3.x with tkinter (usually included in standard Python installations)

## Architecture

### Single-File Monolithic Structure

The entire application is contained in `pos_app.py` with three main components:

1. **Database Class** (lines 7-96): Handles all SQLite operations
   - Database file: `pos_inventory.db` (auto-created on first run)
   - Two tables: `products` (inventory) and `sales` (transaction history)
   - All database operations use direct SQLite connections (no ORM)

2. **POSApplication Class** (lines 100-342): Main GUI application
   - Uses tkinter with ttk widgets for the interface
   - Three-tab notebook interface: Point of Sale, Inventory Dashboard, Add Product
   - Cart stored in memory as a list of dictionaries

3. **Main Execution** (lines 346-349): Application entry point

### Data Flow

- **Sales Process**: Barcode scan → Product lookup → Add to cart (in-memory) → Checkout → Update inventory + Record sale
- **Inventory Management**: Direct database queries refresh the inventory view
- **Product Addition**: Form validation → Insert into database → Refresh inventory display

## Key Implementation Details

### Database Schema

**products table**:
- `id` (PRIMARY KEY, AUTOINCREMENT)
- `barcode` (UNIQUE, used for scanning)
- `name`, `price`, `quantity`, `category`

**sales table**:
- `id` (PRIMARY KEY)
- `product_id` (FOREIGN KEY to products)
- `quantity`, `total`, `timestamp`

### Important Patterns

- Database connections are opened/closed for each operation (no connection pooling)
- Cart is ephemeral (cleared after checkout, lost on app restart)
- Barcode entry field is bound to Enter key for quick scanning
- Product lookup by barcode is case-sensitive
- Inventory quantities are decremented atomically during checkout

### Known Limitations

- Line 283-285: Simplified product lookup in checkout (may not work correctly for all cases)
- No transaction rollback on checkout failure
- No user authentication or multi-user support
- No receipt printing functionality
- Cart items cannot be removed individually or have quantities adjusted

## Development Notes

When modifying this application:
- All GUI updates must happen on the main thread (tkinter requirement)
- Remember to refresh inventory displays after database modifications
- Barcode uniqueness is enforced at database level (IntegrityError on duplicates)
- Price and quantity validations happen in the GUI layer before database insertion
