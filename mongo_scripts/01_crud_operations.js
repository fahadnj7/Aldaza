// Task 2: CRUD operations
// run after migrate and seed_data:
// mongosh "mongodb://localhost:27017/aldaza_db" mongo_scripts/01_crud_operations.js
// the demo documents are deleted at the end
db = db.getSiblingDB("aldaza_db");

function section(title) {
  print("\n" + "=".repeat(70) + "\n" + title + "\n" + "=".repeat(70));
}

// Clean up anything left from a previous run.
db.orders.deleteMany({ reference: /^DEMO-/ });
db.products.deleteMany({ slug: /^demo-/ });
db.materials.deleteMany({ name: /^DEMO / });

const oud = db.materials.findOne({ name: "Oud oil" });
if (!oud) throw new Error("Run `python manage.py seed_data` first.");

/* ======================================================================
 * CREATE
 * ==================================================================== */
section("CREATE 1: insertOne(): a perfume with embedded sizes, recipe and note arrays");
const prodResult = db.products.insertOne({
  name: "Layali",                                    // String
  name_ar: "ليالي",
  slug: "demo-layali",
  category: "perfume",
  description: "Demo product created by 01_crud_operations.js",
  image: "",
  photo: "",
  top_notes: ["Saffron"],                             // Array of strings
  heart_notes: ["Oud", "Taif Rose"],
  base_notes: ["Amber"],
  all_notes: ["saffron", "oud", "taif rose", "amber"],
  variants: [                                         // array of embedded documents (1:N)
    { sku: "LAY-30", size: NumberInt(30), unit: "ml", label: "",
      price: NumberDecimal("14.000"), stock: NumberInt(12), low_stock_at: NumberInt(4) },
    { sku: "LAY-50", size: NumberInt(50), unit: "ml", label: "",
      price: NumberDecimal("21.000"), stock: NumberInt(6), low_stock_at: NumberInt(4) }
  ],
  recipe: [                                           // embedded lines that REFERENCE materials (N:M)
    { material_id: oud._id, material_name: "Oud oil", unit: "ml", amount: NumberDecimal("6.00") }
  ],
  is_active: true,                                    // Boolean
  featured: false,
  created_at: new Date()                              // Date
});
printjson(prodResult);
const layaliId = prodResult.insertedId;

section("CREATE 2: insertMany(): two raw materials (one in ml, one in grams)");
printjson(db.materials.insertMany([
  { name: "DEMO Cardamom oil", name_ar: "هيل", unit: "ml", stock: NumberDecimal("150.00"),
    low_stock_at: NumberDecimal("50.00"), cost_per_unit: NumberDecimal("0.300"), supplier: "" },
  { name: "DEMO Frankincense resin", name_ar: "لبان", unit: "g", stock: NumberDecimal("500.00"),
    low_stock_at: NumberDecimal("100.00"), cost_per_unit: NumberDecimal("0.020"), supplier: "" }
]));

section("CREATE 3: insertOne(): an Instagram order with embedded customer, lines and payment");
const orderResult = db.orders.insertOne({
  reference: "DEMO-0001",
  channel: "instagram",
  status: "new",
  customer: { name: "Noora Janahi", phone: "39998877", area: "Isa Town", address: "" },  // embedded (1:1)
  account_id: null,                                   // no website account: a DM order
  lines: [                                            // price copied on the day of the order
    { product_id: layaliId, sku: "LAY-50", name: "Layali", name_ar: "ليالي", size: "50 ml",
      unit_price: NumberDecimal("21.000"), qty: NumberInt(1), subtotal: NumberDecimal("21.000") }
  ],
  payment: { method: "benefitpay", status: "unpaid", paid_at: null, reference: "" },   // embedded (1:1)
  fulfilment: "delivery",
  items_total: NumberDecimal("21.000"), delivery_fee: NumberDecimal("1.000"), total: NumberDecimal("22.000"),
  notes: "Gift wrap", handled_by: "demo_owner", created_at: new Date(),
  confirmed_at: null, packed_at: null, delivered_at: null, cancelled_at: null
});
printjson(orderResult);
const orderId = orderResult.insertedId;

/* ======================================================================
 * READ
 * ==================================================================== */
section("READ 1: findOne() with an equality match");
printjson(db.products.findOne({ slug: "demo-layali" }));

section("READ 2: find() with field selection (projection): names and prices only");
db.products.find(
  { category: "perfume" },
  { _id: 0, name: 1, name_ar: 1, "variants.size": 1, "variants.price": 1 }
).forEach(printjson);

section("READ 3: query an array of strings: every scent that contains oud");
db.products.find({ all_notes: "oud" }, { _id: 0, name: 1, all_notes: 1 }).forEach(printjson);

section("READ 4: $elemMatch on the embedded variants: a size with 5 or fewer bottles left");
db.products.find(
  { variants: { $elemMatch: { stock: { $lte: 5 } } } },
  { _id: 0, name: 1, "variants.sku": 1, "variants.stock": 1 }
).forEach(printjson);

section("READ 5: query an embedded document: one customer's orders by phone, newest first");
db.orders.find(
  { "customer.phone": "36001122" },
  { _id: 0, reference: 1, channel: 1, status: 1, total: 1, created_at: 1 }
).sort({ created_at: -1 }).limit(5).forEach(printjson);
print("Orders from this number: " + db.orders.countDocuments({ "customer.phone": "36001122" }));

section("READ 6: aggregate(): sales by channel for delivered orders ($group)");
db.orders.aggregate([
  { $match: { status: "delivered" } },
  { $group: { _id: "$channel", orders: { $sum: 1 }, revenue_bhd: { $sum: "$total" } } },
  { $sort: { revenue_bhd: -1 } }
]).forEach(printjson);

section("READ 7: aggregate(): best-selling scents ($unwind the embedded lines)");
db.orders.aggregate([
  { $match: { status: "delivered" } },
  { $unwind: "$lines" },
  { $group: { _id: "$lines.name", bottles: { $sum: "$lines.qty" }, revenue_bhd: { $sum: "$lines.subtotal" } } },
  { $sort: { bottles: -1 } },
  { $limit: 5 }
]).forEach(printjson);

/* ======================================================================
 * UPDATE
 * ==================================================================== */
section("UPDATE 1: updateOne() with $set: confirm the order");
printjson(db.orders.updateOne({ _id: orderId }, { $set: { status: "confirmed", confirmed_at: new Date() } }));

section("UPDATE 2: updateOne() with dot notation on an embedded document: record the payment");
printjson(db.orders.updateOne(
  { _id: orderId },
  { $set: { "payment.status": "paid", "payment.paid_at": new Date(), "payment.reference": "BP-778812" } }
));

section("UPDATE 3: atomic stock reservation with $elemMatch and the positional $ operator");
print("Take 2 x LAY-50 only if at least 2 are left:");
printjson(db.products.updateOne(
  { _id: layaliId, variants: { $elemMatch: { sku: "LAY-50", stock: { $gte: 2 } } } },
  { $inc: { "variants.$.stock": -2 } }
));
print("Try to take 10 x LAY-50 (only 4 left): matches nothing, so nothing changes:");
printjson(db.products.updateOne(
  { _id: layaliId, variants: { $elemMatch: { sku: "LAY-50", stock: { $gte: 10 } } } },
  { $inc: { "variants.$.stock": -10 } }
));
printjson(db.products.findOne({ _id: layaliId }, { _id: 0, "variants.sku": 1, "variants.stock": 1 }));

section("UPDATE 4: $push to an embedded array: add a 100 ml size");
printjson(db.products.updateOne(
  { _id: layaliId },
  { $push: { variants: { sku: "LAY-100", size: NumberInt(100), unit: "ml", label: "",
                         price: NumberDecimal("35.000"), stock: NumberInt(0), low_stock_at: NumberInt(3) } } }
));

section("UPDATE 5: updateMany(): 10% price rise on every size of the demo product ($mul with $[])");
printjson(db.products.updateMany(
  { slug: /^demo-/ },
  { $mul: { "variants.$[].price": NumberDecimal("1.1") } }
));
printjson(db.products.findOne({ _id: layaliId }, { _id: 0, "variants.sku": 1, "variants.price": 1 }));
print("The order still shows the price on the day it was placed:");
printjson(db.orders.findOne({ _id: orderId }, { _id: 0, "lines.sku": 1, "lines.unit_price": 1 }));

section("UPDATE 6: updateMany(): restock both demo materials with $inc");
printjson(db.materials.updateMany({ name: /^DEMO / }, { $inc: { stock: NumberDecimal("100.00") } }));

section("REPLACE: replaceOne(): replace a material document with a corrected version");
printjson(db.materials.replaceOne(
  { name: "DEMO Cardamom oil" },
  { name: "DEMO Cardamom oil", name_ar: "زيت الهيل", unit: "ml", stock: NumberDecimal("240.00"),
    low_stock_at: NumberDecimal("60.00"), cost_per_unit: NumberDecimal("0.280"), supplier: "Muharraq spice market" }
));
printjson(db.materials.findOne({ name: "DEMO Cardamom oil" }, { _id: 0 }));

/* ======================================================================
 * DELETE
 * ==================================================================== */
section("DELETE 1: deleteOne(): remove the demo order");
printjson(db.orders.deleteOne({ _id: orderId }));

section("DELETE 2: deleteMany(): remove the demo materials and product");
printjson(db.materials.deleteMany({ name: /^DEMO / }));
printjson(db.products.deleteMany({ slug: /^demo-/ }));
print("\nDemo data removed. The shop's data is unchanged.");
