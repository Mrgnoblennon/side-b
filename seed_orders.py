# sample orders for the admin dashboard
from database import initialise_database, seed_artists, seed_products, place_order, connect
from seed_data import artists

orders = [
    {
        "customer": {"name": "Walter White", "email": "walter.white@example.com", "phone": "0491570156", "suburb": "Fremantle"},
        "cart": [
            {"product_id": 1, "variant_id": "1-V02", "quantity": 1},
            {"product_id": 4, "variant_id": "4-V01", "quantity": 1},
        ],
    },
    {
        "customer": {"name": "Jesse Pinkman", "email": "jesse.pinkman@example.com", "phone": "0491570157", "suburb": "Perth"},
        "cart": [
            {"product_id": 2, "variant_id": "2-V03", "quantity": 1},
        ],
    },
    {
        "customer": {"name": "Saul Goodman", "email": "saul.goodman@example.com", "phone": "0491570158", "suburb": "Palmyra"},
        "cart": [
            {"product_id": 3, "variant_id": "3-V01", "quantity": 2},
            {"product_id": 8, "variant_id": "8-V01", "quantity": 3},
        ],
    },
    {
        "customer": {"name": "Tony Soprano", "email": "tony.soprano@example.com", "phone": "0491570159", "suburb": "Subiaco"},
        "cart": [
            {"product_id": 7, "variant_id": "7-V04", "quantity": 1},
        ],
    },
    {
        "customer": {"name": "Arthur Morgan", "email": "arthur.morgan@example.com", "phone": "0491570160", "suburb": "Cottesloe"},
        "cart": [
            {"product_id": 5, "variant_id": "5-V02", "quantity": 1},
            {"product_id": 6, "variant_id": "6-V01", "quantity": 1},
        ],
    },
    {
        "customer": {"name": "John Marston", "email": "john.marston@example.com", "phone": "0491570161", "suburb": "Scarborough"},
        "cart": [
            {"product_id": 4, "variant_id": "4-V01", "quantity": 2},
        ],
    },
    {
        "customer": {"name": "Peter Parker", "email": "peter.parker@example.com", "phone": "0491570162", "suburb": "North Fremantle"},
        "cart": [
            {"product_id": 1, "variant_id": "1-V03", "quantity": 1},
            {"product_id": 8, "variant_id": "8-V01", "quantity": 2},
        ],
    },
    {
        "customer": {"name": "Bruce Wayne", "email": "bruce.wayne@example.com", "phone": "0491570163", "suburb": "Claremont"},
        "cart": [
            {"product_id": 2, "variant_id": "2-V04", "quantity": 1},
            {"product_id": 7, "variant_id": "7-V03", "quantity": 1},
        ],
    },
    {
        "customer": {"name": "Lara Croft", "email": "lara.croft@example.com", "phone": "0491570164", "suburb": "Leederville"},
        "cart": [
            {"product_id": 6, "variant_id": "6-V01", "quantity": 2},
        ],
    },
    {
        "customer": {"name": "Ellen Ripley", "email": "ellen.ripley@example.com", "phone": "0491570165", "suburb": "South Fremantle"},
        "cart": [
            {"product_id": 3, "variant_id": "3-V01", "quantity": 1},
            {"product_id": 5, "variant_id": "5-V01", "quantity": 1},
            {"product_id": 8, "variant_id": "8-V01", "quantity": 1},
        ],
    },
]

if __name__ == "__main__":
    initialise_database()
    seed_artists(artists)
    seed_products(artists)

    # skip sample customers who already have an order
    for order in orders:
        customer = order["customer"]
        with connect() as db:
            existing = db.execute("SELECT id FROM orders WHERE email = ?", (customer["email"],)).fetchone()
        if not existing:
            place_order(customer, order["cart"])
            print("Created order for " + customer["name"])
