import sqlite3
import math

def round_half_up(n):
    """
    Round using standard rounding rules:
    - Numbers with .5 and above round UP to the next whole integer
    - Numbers with less than .5 round DOWN to the previous whole integer
    """
    return math.floor(n + 0.5)

def round_prices():
    """Round all price values in products table to whole integers"""
    db_name = "pos_inventory.db"

    # Connect to database
    conn = sqlite3.connect(db_name)
    cursor = conn.cursor()

    # Get all products with their current prices
    cursor.execute('SELECT id, name, price FROM products')
    products = cursor.fetchall()

    # Track changes
    changes = []
    total_updated = 0

    print(f"Processing {len(products)} products...")
    print("-" * 60)

    # Round each price value
    for product_id, name, price in products:
        if price is None:
            price = 0.0

        # Use round_half_up function for standard rounding
        rounded_price = round_half_up(price)

        # Only update if value changed
        if rounded_price != price:
            cursor.execute('UPDATE products SET price = ? WHERE id = ?', (rounded_price, product_id))
            changes.append((name, price, rounded_price))
            total_updated += 1

    # Commit changes
    conn.commit()

    # Display summary
    print(f"\nSummary:")
    print(f"Total products: {len(products)}")
    print(f"Products updated: {total_updated}")

    if changes:
        print(f"\nExample changes (showing up to 10):")
        for i, (name, old_price, new_price) in enumerate(changes[:10]):
            print(f"  {name}: ${old_price} -> ${new_price}")

        if len(changes) > 10:
            print(f"  ... and {len(changes) - 10} more")
    else:
        print("\nNo changes needed - all prices were already whole integers!")

    # Verify results
    cursor.execute('SELECT COUNT(*) FROM products WHERE price != ROUND(price)')
    non_integer_count = cursor.fetchone()[0]

    if non_integer_count == 0:
        print("\nVerification: All price values are now whole integers!")
    else:
        print(f"\nWarning: {non_integer_count} products still have non-integer prices")

    conn.close()
    print("\nDone!")

if __name__ == "__main__":
    round_prices()
