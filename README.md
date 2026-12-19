# Al Daza Perfumes: "An order, stock and production system for a Bahraini perfume business.

A web application for **Al Daza Perfumes** (الدزة للعطور والبخور), a Bahraini business that blends its own perfumes and bakhoor and sells them through Instagram, WhatsApp and online.

Built by Fahad Mubarak Alghenaim (202402283) with **Django 5.2 LTS**, **MongoDB** (via the official `django-mongodb-backend`) and **Bootstrap 5.3**, for IT7405.

## Functionalities

1. **Catalogue and stock**: products with Arabic and English names, photos, fragrance notes and several sizes, each with its own price and stock. Customers browse and filter by category or note; sold-out sizes can't be ordered; low stock is flagged.
2. **Orders from every channel**: customers order on the website; the owner logs Instagram and WhatsApp orders in the same list (returning customers are recognised by phone number). Orders move new → confirmed → packed → delivered; stock is reserved atomically when an order is placed and returned if it is cancelled; unpaid BenefitPay and transfer orders are tracked until paid.
3. **Production batches**: each product has a recipe (materials per 100 ml or 100 g). Before blending, the owner sees exactly how much of each oil a batch needs and whether there is enough; making the batch uses up the materials and adds the bottles to stock.

## Requirements

- Python 3.10 or newer
- MongoDB Community Server 7.0 or 8.0 running locally, or a MongoDB Atlas cluster
- mongosh (only for the scripts in `mongo_scripts/`)
- Internet access in the browser (Bootstrap and fonts load from a CDN)

## Run it

```bash
python -m venv venv
venv\Scripts\activate          # Windows
source venv/bin/activate       # macOS / Linux
pip install -r requirements.txt

python manage.py migrate            # creates the collections
python manage.py createsuperuser    # admin account for /admin/
python manage.py seed_data          # catalogue + ~10,000 demo orders; --reset to reload
python manage.py runserver          # http://127.0.0.1:8000
```

The database is `aldaza_db` on `mongodb://localhost:27017/`. To use another server (e.g. Atlas), change `HOST` in `DATABASES` in `aldaza/settings.py`.

Demo logins (password `AldazaDemo#2026`): `demo_owner` (the Studio), `demo_customer`.

The ten products, their prices and photos are real. Fragrance notes, recipes, stock levels, customers and orders are placeholders; edit them in the Studio.

## MongoDB scripts (Task 2)

```bash
mongosh "mongodb://localhost:27017/aldaza_db" mongo_scripts/01_crud_operations.js
mongosh "mongodb://localhost:27017/aldaza_db" mongo_scripts/02_indexes_and_explain.js
```

The second script creates the indexes on `customer.phone`, `payment.status` and `all_notes`. It runs explain("executionStats") on the two order queries before and after their indexes are created.

## Project structure

```
aldaza/                 project package: settings, root URLs
shop/                   the application
  models.py             Product (embedded sizes, recipe, notes), Material, Order (embedded customer,
                        lines, payment), Batch (embedded materials used)
  services.py           business rules for the three functionalities
  apps.py               app config + the MongoDB configs for admin, auth, contenttypes
  forms.py, views.py, urls.py, admin.py, context_processors.py
  templates/shop/       customer pages      templates/studio/   owner pages
  static/shop/          theme, logo, product photos
  management/commands/seed_data.py
mongo_migrations/       migrations for Django's built-in apps using ObjectId keys
mongo_scripts/          mongosh scripts for CRUD, indexes and explain()
```

## Migration commands used

```bash
python manage.py makemigrations admin auth contenttypes
python manage.py makemigrations shop
python manage.py migrate
```

The migration files are included, so only `migrate` is needed to run the project.
