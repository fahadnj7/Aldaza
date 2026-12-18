"""
Loads the products, materials, demo users and about 10,000 test orders
so explain() has enough data to show a difference.

    python manage.py seed_data
    python manage.py seed_data --reset
"""
import random
from datetime import timedelta
from decimal import Decimal as D

from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from shop.forms import AREAS
from shop.models import (
    Batch, CustomerInfo, Material, MaterialUse, Order, OrderLine, Payment, Product, RecipeLine, Variant,
)

DEMO_PASSWORD = "AldazaDemo#2026"
Q3 = D("0.001")

MATERIALS = [
    # name, arabic, unit, stock, alert at, cost per unit, supplier
    ("Oud oil", "دهن العود", "ml", 40, 100, "0.900", "Assam agarwood distiller"),
    ("Taif rose oil", "دهن الورد الطائفي", "ml", 180, 60, "0.750", "Taif rose farm"),
    ("Saffron extract", "زعفران", "ml", 90, 40, "0.600", ""),
    ("White musk", "مسك أبيض", "ml", 600, 150, "0.080", ""),
    ("Amber accord", "عنبر", "ml", 420, 120, "0.120", ""),
    ("Sandalwood oil", "صندل", "ml", 300, 100, "0.200", ""),
    ("Bergamot oil", "برغموت", "ml", 260, 80, "0.060", ""),
    ("Jasmine absolute", "ياسمين", "ml", 110, 50, "0.350", ""),
    ("Vanilla extract", "فانيلا", "ml", 200, 60, "0.050", ""),
    ("Patchouli oil", "باتشولي", "ml", 150, 50, "0.070", ""),
    ("Leather accord", "جلد", "ml", 120, 40, "0.150", ""),
    ("Perfumer's alcohol", "كحول العطور", "ml", 9000, 3000, "0.004", ""),
    ("Carrier oil", "زيت حامل", "ml", 2500, 800, "0.008", ""),
    ("Agarwood chips", "خشب العود", "g", 800, 300, "0.050", ""),
    ("Bakhoor paste base", "عجينة البخور", "g", 1500, 500, "0.010", ""),
]

# name, arabic, slug, category, photo, description, (top, heart, base), variants, recipe (per 100), featured, weight
PRODUCTS = [
    ("Maali", "معالي", "maali", "perfume", "maali.jpg",
     "Oud and saffron in a black gift box with gold calligraphy.",
     (["Saffron", "Bergamot"], ["Taif Rose", "Oud"], ["Amber", "Musk"]),
     [("MAA-50", 50, "ml", "", "23.000", 3, 5)],
     [("Oud oil", 6), ("Taif rose oil", 4), ("Saffron extract", 2), ("Amber accord", 4), ("White musk", 3),
      ("Bergamot oil", 1), ("Perfumer's alcohol", 80)], True, 9),
    ("Izz", "عز", "izz", "perfume", "izz.jpg",
     "A deep, smoky oud with leather and sandalwood.",
     (["Cardamom", "Saffron"], ["Oud", "Leather"], ["Sandalwood", "Amber"]),
     [("IZZ-50", 50, "ml", "", "20.000", 14, 5)],
     [("Oud oil", 5), ("Leather accord", 4), ("Sandalwood oil", 4), ("Amber accord", 4), ("Saffron extract", 1),
      ("Perfumer's alcohol", 82)], True, 10),
    ("Razza", "رزة", "razza", "perfume", "razza.jpg",
     "Bright and floral: jasmine and rose over soft musk.",
     (["Bergamot"], ["Jasmine", "Taif Rose"], ["Musk", "Vanilla"]),
     [("RAZ-50", 50, "ml", "", "20.000", 0, 5)],
     [("Bergamot oil", 3), ("Jasmine absolute", 4), ("Taif rose oil", 3), ("White musk", 5), ("Vanilla extract", 3),
      ("Perfumer's alcohol", 82)], False, 9),
    ("Al Ghaliya", "الغالية", "al-ghaliya", "set", "al-ghaliya.jpg",
     "Gift set: the perfume with its matching all-over spray, in a burgundy box.",
     (["Saffron"], ["Taif Rose", "Patchouli"], ["Leather", "Amber"]),
     [("GHL-SET", 200, "ml", "Gift set: 100 ml perfume + 100 ml all-over spray", "25.000", 6, 3)],
     [("Patchouli oil", 3), ("Saffron extract", 2), ("Taif rose oil", 3), ("Leather accord", 3), ("Amber accord", 4),
      ("Perfumer's alcohol", 85)], True, 6),
    ("Ashjan", "أشجان", "ashjan", "body_spray", "ashjan.jpg",
     "A soft, powdery all-over spray for body and hair.",
     (["Bergamot", "Pear"], ["Jasmine", "White Flowers"], ["Musk", "Vanilla"]),
     [("ASH-100", 100, "ml", "", "15.000", 18, 6)],
     [("Jasmine absolute", 2), ("White musk", 4), ("Vanilla extract", 2), ("Bergamot oil", 2),
      ("Perfumer's alcohol", 90)], True, 14),
    ("Ghaim", "غيم", "ghaim", "mist", "ghaim.jpg",
     "A 250 ml eau de parfum mist with a trigger spray.",
     (["Bergamot"], ["Taif Rose", "Jasmine"], ["Musk", "Amber"]),
     [("GHM-250", 250, "ml", "", "12.000", 22, 6)],
     [("Taif rose oil", 1), ("Jasmine absolute", 1), ("White musk", 3), ("Amber accord", 2),
      ("Perfumer's alcohol", 93)], False, 12),
    ("Mukhamariya Al Oud", "مخمرية العود", "mukhamariya-al-oud", "oil", "mukhamariya-al-oud.jpg",
     "Rich mukhamariya with oud, rose and saffron, in a gold-trimmed crystal bottle.",
     (["Saffron"], ["Taif Rose", "Oud"], ["Amber", "Musk"]),
     [("MKH-30", 30, "ml", "", "15.000", 9, 4)],
     [("Oud oil", 10), ("Taif rose oil", 8), ("Saffron extract", 3), ("Amber accord", 10), ("White musk", 9),
      ("Carrier oil", 60)], False, 6),
    ("Bakhoor Zayed", "بخور زايد", "bakhoor-zayed", "bakhoor", "bakhoor-zayed.jpg",
     "Hand-rolled bakhoor in an ornate gold jar.",
     (["Oud"], ["Sandalwood"], ["Amber", "Musk"]),
     [("BKZ-50", 50, "g", "", "12.000", 11, 4)],
     [("Agarwood chips", 55), ("Bakhoor paste base", 35), ("Oud oil", 5), ("Sandalwood oil", 3), ("Amber accord", 2)],
     False, 10),
    ("White Musk", "مسك أبيض", "white-musk", "oil", "white-musk.jpg",
     "Clean white musk. An everyday favourite.",
     ([], ["White Musk"], ["Vanilla", "Musk"]),
     [("WMU-50", 50, "ml", "", "7.000", 30, 8)],
     [("White musk", 25), ("Vanilla extract", 5), ("Carrier oil", 70)], False, 18),
    ("Judhoor Al Oud", "جذور العود", "judhoor-al-oud", "perfume", "judhoor-al-oud.jpg",
     "Woody oud with sandalwood. Great value for an oud.",
     (["Saffron"], ["Oud"], ["Sandalwood", "Amber"]),
     [("JDO-50", 50, "ml", "", "8.000", 4, 5)],
     [("Oud oil", 4), ("Sandalwood oil", 5), ("Amber accord", 4), ("Saffron extract", 1), ("Perfumer's alcohol", 86)],
     False, 14),
]

FIRST = ["Fatima", "Maryam", "Noora", "Sara", "Zainab", "Aisha", "Hessa", "Latifa", "Reem", "Dana", "Huda", "Amna",
         "Shaikha", "Muneera", "Layla", "Ahmed", "Mohammed", "Ali", "Hamad", "Khalid", "Yusuf", "Abdulla", "Salman",
         "Jassim", "Isa", "Hussain", "Faisal", "Omar", "Rashid", "Mubarak"]
LAST = ["Al Doseri", "Al Kooheji", "Al Mannai", "Al Sayed", "Al Hashimi", "Al Ansari", "Al Mahmood", "Al Buainain",
        "Al Jalahma", "Al Musallam", "Al Shirawi", "Al Zayani", "Bukhammas", "Janahi", "Fakhro", "Al Moosawi"]


class Command(BaseCommand):
    help = "Load the Al Daza catalogue, materials, demo accounts and order history."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete shop data and demo users first.")
        parser.add_argument("--orders", type=int, default=10000, help="Number of historical orders (default 10000).")
        parser.add_argument("--seed", type=int, default=7405)

    def handle(self, *args, **opts):
        random.seed(opts["seed"])
        if opts["reset"]:
            for model in (Order, Batch, Product, Material):
                model.objects.all().delete()
            User.objects.filter(username__startswith="cust").delete()
            User.objects.filter(username__startswith="demo_").delete()
            self.stdout.write("Existing shop data removed.")
        if Product.objects.exists():
            self.stdout.write(self.style.WARNING("Products already exist. Use --reset to reload."))
            return

        pw = make_password(DEMO_PASSWORD)
        owner, _ = User.objects.get_or_create(username="demo_owner", defaults={
            "first_name": "Al Daza Owner", "email": "owner@example.com", "password": pw, "is_staff": True})
        demo, _ = User.objects.get_or_create(username="demo_customer", defaults={
            "first_name": "Maryam Ali", "email": "customer@example.com", "password": pw})

        materials = self._materials()
        products = self._products(materials)
        customers = self._customers(pw)
        n = self._orders(products, customers, opts["orders"], owner)
        self._batches(products, materials, owner)
        self._demo_orders(products, demo, owner)
        self.stdout.write(self.style.SUCCESS(
            f"Loaded {len(products)} products, {len(materials)} materials and {n} orders.\n"
            f"Demo logins (password {DEMO_PASSWORD}): demo_owner (Studio), demo_customer"
        ))

    # ------------------------------------------------------------------
    def _materials(self):
        Material.objects.bulk_create([
            Material(name=n, name_ar=ar, unit=u, stock=D(s), low_stock_at=D(low), cost_per_unit=D(c), supplier=sup)
            for n, ar, u, s, low, c, sup in MATERIALS
        ])
        return {m.name: m for m in Material.objects.all()}

    def _products(self, materials):
        objs = []
        for name, ar, slug, cat, img, desc, (top, heart, base), variants, recipe, featured, _ in PRODUCTS:
            p = Product(
                name=name, name_ar=ar, slug=slug, category=cat, image=img, description=desc,
                top_notes=top, heart_notes=heart, base_notes=base, featured=featured,
                variants=[Variant(sku=s, size=sz, unit=u, label=lb, price=D(pr), stock=st, low_stock_at=low)
                          for s, sz, u, lb, pr, st, low in variants],
                recipe=[RecipeLine(material_id=materials[m].pk, material_name=m, unit=materials[m].unit, amount=D(a))
                        for m, a in recipe],
            )
            p.save()   # save() fills all_notes
            objs.append(p)
        return objs

    def _customers(self, pw):
        # about 420 customers, the first 80 have website accounts
        phones, people = set(), []
        # A loyal regular whose history is used for Query 1 in the report.
        people.append(("Maryam Ali", "36001122", "Riffa"))
        phones.add("36001122")
        while len(people) < 420:
            phone = random.choice("3366") + str(random.choice([3, 4, 5, 6, 7, 8, 9])) + f"{random.randint(0, 999999):06d}"
            if phone in phones:
                continue
            phones.add(phone)
            people.append((f"{random.choice(FIRST)} {random.choice(LAST)}", phone, random.choice(AREAS)))
        User.objects.bulk_create([
            User(username=f"cust{i:03d}", first_name=people[i][0], email=f"cust{i:03d}@example.com", password=pw)
            for i in range(1, 81)
        ])
        accounts = {u.username: u for u in User.objects.filter(username__startswith="cust")}
        return [
            {"name": n, "phone": ph, "area": a, "account": accounts.get(f"cust{i:03d}"),
             "weight": 3 if i == 0 else random.choice([1, 1, 1, 2, 3, 5])}
            for i, (n, ph, a) in enumerate(people)
        ]

    def _order(self, products, weights, cust, created, owner, *, status, channel=None):
        lines = []
        k = min(random.choices([1, 2, 3], weights=[65, 27, 8])[0], sum(weights))
        for p in random.sample(products, k=k, counts=weights):
            if any(l.product_id == p.pk for l in lines):
                continue
            v = p.variants[0]
            qty = random.choices([1, 2, 3], weights=[80, 16, 4])[0]
            lines.append(OrderLine(product_id=p.pk, sku=v.sku, name=p.name, name_ar=p.name_ar, size=v.display,
                                   unit_price=v.price, qty=qty, subtotal=(v.price * qty).quantize(Q3)))
        items = sum((l.subtotal for l in lines), D("0"))
        channel = channel or (random.choices(["instagram", "whatsapp", "website", "in_person"], [45, 40, 12, 3])[0]
                              if cust["account"] else random.choices(["instagram", "whatsapp", "in_person"], [50, 46, 4])[0])
        fulfil = "pickup" if channel == "in_person" or random.random() < .18 else "delivery"
        fee = D("0") if fulfil == "pickup" or items >= 30 else D("1.000")
        method = random.choices(["cash", "benefitpay", "bank_transfer"], [40, 50, 10])[0]
        stamps = {}
        if status in ("confirmed", "packed", "delivered"):
            stamps["confirmed_at"] = created + timedelta(hours=random.randint(1, 10))
        if status in ("packed", "delivered"):
            stamps["packed_at"] = stamps["confirmed_at"] + timedelta(hours=random.randint(2, 30))
        if status == "delivered":
            stamps["delivered_at"] = stamps["packed_at"] + timedelta(hours=random.randint(2, 36))
        if status == "cancelled":
            stamps["cancelled_at"] = created + timedelta(hours=random.randint(1, 48))
        paid = status == "delivered" or (method != "cash" and status in ("confirmed", "packed") and random.random() < .55)
        return Order(
            reference=f"AD{created:%y%m}-{len(self._refs) + 1:05d}", channel=channel, status=status,
            customer=CustomerInfo(name=cust["name"], phone=cust["phone"],
                                  area=cust["area"] if fulfil == "delivery" else "", address=""),
            account=cust["account"] if channel == "website" else None,
            lines=lines, fulfilment=fulfil, items_total=items, delivery_fee=fee, total=items + fee,
            payment=Payment(method=method, status="paid" if paid else "unpaid",
                            paid_at=(stamps.get("delivered_at") or created + timedelta(hours=2)) if paid else None),
            handled_by=owner.username, created_at=created, **stamps,
        )

    def _orders(self, products, customers, count, owner):
        now = timezone.now()
        weights = [w for *_, w in PRODUCTS]
        cw = [c["weight"] for c in customers]
        self._refs = []
        orders = []
        for _ in range(count):
            # About three years of trading, busier in recent months and before
            # Eid / National Day (December). Only the last few days have open orders.
            days_ago = int(random.triangular(0, 1095, 0))
            created = now - timedelta(days=days_ago, hours=random.randint(0, 23), minutes=random.randint(0, 59))
            if created.month == 12 and random.random() < .3:
                created -= timedelta(days=random.randint(0, 3))
            cust = random.choices(customers, weights=cw)[0]
            if days_ago > 4:
                status = "cancelled" if random.random() < .05 else "delivered"
            elif days_ago >= 2:
                status = random.choices(["delivered", "packed", "confirmed", "cancelled"], [75, 10, 10, 5])[0]
            else:
                status = random.choices(["new", "confirmed", "packed", "delivered"], [30, 30, 20, 20])[0]
            o = self._order(products, weights, cust, created, owner, status=status)
            self._refs.append(o.reference)
            orders.append(o)
        field = Order._meta.get_field("created_at")
        field.auto_now_add = False   # keep the historical dates
        try:
            Order.objects.bulk_create(orders, batch_size=1000)
        finally:
            field.auto_now_add = True
        return len(orders)

    def _batches(self, products, materials, owner):
        # some old batches for the production page
        now = timezone.now()
        field = Batch._meta.get_field("created_at")
        field.auto_now_add = False
        batches = []
        for i in range(48):
            p = random.choice(products)
            v = p.variants[0]
            qty = random.choice([10, 12, 15, 20, 24, 30])
            used = [MaterialUse(material_id=r.material_id, name=r.material_name, unit=r.unit,
                                amount=(r.amount * v.size * qty / 100).quantize(D("0.01"))) for r in p.recipe]
            cost = sum(((u.amount * materials[u.name].cost_per_unit).quantize(Q3) for u in used), D("0"))
            batches.append(Batch(reference=f"B{i + 1:04d}", product=p, product_name=p.name, sku=v.sku, size=v.display,
                                 quantity=qty, materials_used=used, material_cost=cost, made_by=owner.username,
                                 created_at=now - timedelta(days=int(random.triangular(1, 520, 1)))))
        try:
            Batch.objects.bulk_create(batches)
        finally:
            field.auto_now_add = True

    def _demo_orders(self, products, demo, owner):
        # a few orders for demo_customer in different states
        by_slug = {p.slug: p for p in products}
        cust = {"name": "Maryam Ali", "phone": "36001122", "area": "Riffa", "account": demo}
        now = timezone.now()
        specs = [("delivered", 40, ["maali", "white-musk"]), ("delivered", 12, ["ashjan"]),
                 ("packed", 1, ["izz"]), ("new", 0, ["ghaim", "white-musk"])]
        field = Order._meta.get_field("created_at")
        field.auto_now_add = False
        try:
            for i, (status, days, slugs) in enumerate(specs):
                o = self._order([by_slug[s] for s in slugs], [1] * len(slugs), cust,
                                now - timedelta(days=days, hours=2), owner, status=status, channel="website")
                o.reference = f"AD{o.created_at:%y%m}-W{i + 1:03d}"
                o.lines = [OrderLine(product_id=by_slug[s].pk, sku=by_slug[s].variants[0].sku, name=by_slug[s].name,
                                     name_ar=by_slug[s].name_ar, size=by_slug[s].variants[0].display,
                                     unit_price=by_slug[s].variants[0].price, qty=1,
                                     subtotal=by_slug[s].variants[0].price) for s in slugs]
                o.items_total = sum((l.subtotal for l in o.lines), D("0"))
                o.fulfilment, o.customer.area = "delivery", "Riffa"
                o.delivery_fee = D("0") if o.items_total >= 30 else D("1.000")
                o.total = o.items_total + o.delivery_fee
                if status == "packed":
                    o.payment = Payment(method="benefitpay", status="unpaid")
                if status == "new":
                    o.payment = Payment(method="cash", status="unpaid")
                o.save()
        finally:
            field.auto_now_add = True
