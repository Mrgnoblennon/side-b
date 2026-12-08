# SIDE B.

SIDE B. is an unofficial music and merchandise website for exploring artists, reading about their backgrounds and browsing their merch. The shop includes a working cart, checkout and admin dashboard. All purchases are simulated — no real payments are taken.

Built with HTML, CSS, JavaScript, Python (Flask), Jinja and SQLite. Images are hosted on Cloudinary.

## Getting started

You will need Python 3 and pip installed. Download or clone the repository and open a terminal in the project folder.

```bash
python3 -m pip install -r requirements.txt
python3 app.py
```

Open http://localhost:5001 in your browser.

On Windows, use `python` instead of `python3` if needed.

The SQLite database is created and populated with sample artists, products and orders on the first run. No separate database installation is required.

## Using the website

- Browse artists and their merchandise, or visit the shop to filter products.
- Select a product, choose an option if required and add it to your cart.
- Update quantities or remove items in the cart.
- Enter your details at checkout to complete a simulated order.
- Switch between light and dark mode using the theme control.

## Admin dashboard

To enable admin access locally on macOS or Linux, set a password before starting the app:

```bash
export SIDE_B_ADMIN_PASSWORD="your-own-password"
python3 app.py
```

On Windows PowerShell:

```powershell
$env:SIDE_B_ADMIN_PASSWORD = "your-own-password"
python app.py
```

Visit http://localhost:5001/admin/login and enter the password you set.

The dashboard lets you view orders, customer details, revenue, costs and gross profit, as well as manage artists, products, categories and stock.

## Environment variables

- `SIDE_B_ADMIN_PASSWORD` — required for admin access.
- `SIDE_B_SECRET_KEY` — set a unique, random secret for deployed instances.
- `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET` — required for uploading new images through the admin dashboard. Existing hosted images do not require these credentials to display.

For deployment, install dependencies from `requirements.txt` and use `gunicorn app:app` as the start command.

## AI Acknowledgement

ChatGPT was used throughout the development of SIDE B to assist with ideas, direction, debugging, troubleshooting, database implementation and improving website design and functionality.

## Disclaimer

SIDE B. is an unofficial demo storefront and is not affiliated with or endorsed by the featured artists including the video on the homescreen. Its for education purposes, take it easy!
