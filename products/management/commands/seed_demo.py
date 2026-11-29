from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from businesses.models import Business
from products.models import Category, Product, Unit

UNITS = {
    "pcs": "Piece", "pk": "Pack", "kg": "Kilogram",
    "ltr": "Litre", "svc": "Service", "plt": "Plate",
}

# (name, category, unit, cost, price)
DEMO = {
    "general_retail": [
        ("Sugar 1kg", "Groceries", "pk", 150, 190), ("Cooking Oil 1L", "Groceries", "ltr", 280, 340),
        ("Wheat Flour 2kg", "Groceries", "pk", 190, 235), ("Bar Soap", "Household", "pcs", 45, 70),
        ("Toothpaste", "Household", "pcs", 120, 160), ("Bottled Water 500ml", "Drinks", "pcs", 25, 40),
        ("Soda 500ml", "Drinks", "pcs", 45, 70), ("Exercise Book", "Stationery", "pcs", 35, 60),
    ],
    "supermarket": [
        ("Milk 500ml", "Dairy", "pcs", 50, 65), ("Bread 400g", "Bakery", "pcs", 55, 70),
        ("Rice 2kg", "Groceries", "pk", 320, 390), ("Eggs Tray", "Groceries", "pk", 400, 470),
        ("Tomatoes 1kg", "Fresh Produce", "kg", 60, 90), ("Laundry Detergent 1kg", "Household", "pk", 230, 290),
        ("Juice 1L", "Drinks", "ltr", 120, 160), ("Tissue Paper 4pk", "Household", "pk", 130, 180),
    ],
    "pharmacy": [
        ("Paracetamol 500mg x10", "Pain Relief", "pk", 15, 30), ("Amoxicillin 500mg x10", "Antibiotics", "pk", 120, 200),
        ("ORS Sachet", "Rehydration", "pcs", 20, 40), ("Cough Syrup 100ml", "Cold & Flu", "pcs", 150, 250),
        ("Antacid Tablets x12", "Digestive", "pk", 40, 80), ("Plasters x20", "First Aid", "pk", 50, 100),
        ("Hand Sanitizer 100ml", "First Aid", "pcs", 80, 150), ("Vitamin C x30", "Supplements", "pk", 250, 400),
    ],
    "restaurant": [
        ("Chicken & Chips", "Mains", "plt", 250, 450), ("Beef Stew & Ugali", "Mains", "plt", 200, 350),
        ("Pilau", "Mains", "plt", 150, 280), ("Chapati", "Sides", "pcs", 12, 30),
        ("Tea", "Drinks", "pcs", 15, 50), ("Fresh Juice", "Drinks", "pcs", 60, 150),
        ("Soda 300ml", "Drinks", "pcs", 35, 70), ("Samosa", "Snacks", "pcs", 15, 40),
    ],
    "salon": [
        ("Haircut", "Services", "svc", 0, 300), ("Shave", "Services", "svc", 0, 150),
        ("Braids", "Services", "svc", 100, 1500), ("Manicure", "Services", "svc", 50, 600),
        ("Shampoo 250ml", "Products", "pcs", 250, 400), ("Hair Oil 150ml", "Products", "pcs", 180, 300),
        ("Relaxer Kit", "Products", "pcs", 500, 800), ("Wash & Blow-dry", "Services", "svc", 30, 500),
    ],
    "hardware": [
        ("Cement 50kg", "Building", "pcs", 700, 780), ("Iron Sheet 3m", "Roofing", "pcs", 750, 900),
        ("Nails 3in 1kg", "Fasteners", "kg", 150, 200), ("Paint 4L White", "Paint", "pcs", 1200, 1500),
        ("Claw Hammer", "Tools", "pcs", 350, 500), ("PVC Pipe 1in 3m", "Plumbing", "pcs", 300, 420),
        ("Padlock", "Security", "pcs", 150, 250), ("Binding Wire 1kg", "Fasteners", "kg", 160, 220),
    ],
    "wholesale": [
        ("Sugar 50kg Bag", "Bulk Foods", "pk", 6800, 7200), ("Rice 25kg Bag", "Bulk Foods", "pk", 3000, 3300),
        ("Cooking Oil 20L", "Bulk Foods", "pk", 4200, 4600), ("Maize Flour 24x2kg", "Bulk Foods", "pk", 2400, 2650),
        ("Soap Carton 48pcs", "Household", "pk", 1800, 2100), ("Water 500ml x24", "Drinks", "pk", 420, 520),
        ("Soda 300ml x24", "Drinks", "pk", 900, 1100), ("Toilet Paper 40pk", "Household", "pk", 1500, 1750),
    ],
    "fashion": [
        ("T-Shirt", "Tops", "pcs", 350, 700), ("Jeans", "Bottoms", "pcs", 900, 1800),
        ("Dress", "Dresses", "pcs", 1000, 2200), ("Sneakers", "Shoes", "pcs", 1500, 3000),
        ("Handbag", "Accessories", "pcs", 800, 1600), ("Belt", "Accessories", "pcs", 250, 600),
        ("Hoodie", "Tops", "pcs", 900, 1900), ("Socks 3pk", "Accessories", "pk", 150, 350),
    ],
    "electronics": [
        ("Phone Charger", "Accessories", "pcs", 250, 500), ("Earphones", "Accessories", "pcs", 200, 450),
        ("Power Bank 10000mAh", "Accessories", "pcs", 1200, 2000), ("Phone Case", "Accessories", "pcs", 100, 300),
        ("Screen Protector", "Accessories", "pcs", 50, 200), ("USB Flash Drive 32GB", "Storage", "pcs", 500, 800),
        ("Bluetooth Speaker", "Audio", "pcs", 1500, 2500), ("Smartphone Basic", "Phones", "pcs", 6000, 8000),
    ],
}
DEMO["other"] = DEMO["general_retail"]


class Command(BaseCommand):
    help = "Load sample categories, units and products for a business so you can test the POS immediately."

    def add_arguments(self, parser):
        parser.add_argument("--business", help="Business id or exact name (default: first business)")
        parser.add_argument("--type", choices=sorted(DEMO), help="Sample set (default: the business type)")
        parser.add_argument("--tax", default="16.00", help="Tax rate for demo products (default 16.00)")

    @transaction.atomic
    def handle(self, *args, **opts):
        ref = opts.get("business")
        if ref:
            qs = Business.objects.filter(pk=int(ref)) if ref.isdigit() else Business.objects.filter(name=ref)
        else:
            qs = Business.objects.order_by("id")
        business = qs.first()
        if not business:
            raise CommandError("Business not found. Register one first or pass --business.")

        kind = opts.get("type") or getattr(business, "business_type", "general_retail")
        rows = DEMO.get(kind, DEMO["general_retail"])
        tax = Decimal(opts["tax"])

        units = {}
        for abbr, name in UNITS.items():
            units[abbr] = (
                Unit.objects.filter(business=business, abbreviation=abbr).first()
                or Unit.objects.filter(business=business, name=name).first()
                or Unit.objects.create(business=business, name=name, abbreviation=abbr)
            )

        created = 0
        for i, (name, cat, unit, cost, price) in enumerate(rows, start=1):
            category, _ = Category.objects.get_or_create(business=business, name=cat)
            _, was_new = Product.objects.get_or_create(
                business=business,
                sku=f"DEMO-{kind[:4].upper()}-{i:02d}",
                defaults=dict(
                    name=name, category=category, unit=units[unit],
                    cost_price=Decimal(cost), selling_price=Decimal(price),
                    tax_rate=tax, track_stock=False, reorder_level=0, is_active=True,
                ),
            )
            created += int(was_new)

        self.stdout.write(self.style.SUCCESS(
            f"{business.name}: {created} new '{kind}' demo products ({len(rows) - created} already existed)."
        ))
