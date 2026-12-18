// Task 2: indexes and explain("executionStats")
// run after migrate and seed_data:
// mongosh "mongodb://localhost:27017/aldaza_db" mongo_scripts/02_indexes_and_explain.js

db = db.getSiblingDB("aldaza_db");

print("Number of documents:");
printjson({
  products: db.products.countDocuments(),
  materials: db.materials.countDocuments(),
  orders: db.orders.countDocuments(),
  batches: db.batches.countDocuments()
});

// remove the indexes first so the "before" results don't use them
// (try/catch because they don't exist the first time)
try { db.orders.dropIndex("customer_phone_idx"); } catch (e) {}
try { db.orders.dropIndex("unpaid_idx"); } catch (e) {}
try { db.products.dropIndex("all_notes_idx"); } catch (e) {}

// shows the important parts of the explain output
function showStats(result) {
  printjson(result.queryPlanner.winningPlan);
  printjson({
    nReturned: result.executionStats.nReturned,
    totalKeysExamined: result.executionStats.totalKeysExamined,
    totalDocsExamined: result.executionStats.totalDocsExamined,
    executionTimeMillis: result.executionStats.executionTimeMillis
  });
}


// ---- QUERY 1: one customer's orders by phone, newest first ----
print("\n===== QUERY 1: orders from 36001122, newest first =====");

print("\nBefore the index:");
showStats(db.orders.find({ "customer.phone": "36001122" }).sort({ created_at: -1 }).explain("executionStats"));

// customer.phone is inside the embedded customer document
db.orders.createIndex({ "customer.phone": 1, created_at: -1 }, { name: "customer_phone_idx" });

print("\nAfter the index:");
showStats(db.orders.find({ "customer.phone": "36001122" }).sort({ created_at: -1 }).explain("executionStats"));


// ---- QUERY 2: unpaid BenefitPay / transfer orders, oldest first ----
print("\n===== QUERY 2: unpaid orders, oldest first =====");
const unpaid = { "payment.status": "unpaid", "payment.method": { $ne: "cash" }, status: { $ne: "cancelled" } };

print("\nBefore the index:");
showStats(db.orders.find(unpaid).sort({ created_at: 1 }).explain("executionStats"));

db.orders.createIndex({ "payment.status": 1, created_at: 1 }, { name: "unpaid_idx" });

print("\nAfter the index:");
showStats(db.orders.find(unpaid).sort({ created_at: 1 }).explain("executionStats"));


// ---- multikey index on the all_notes array ----
print("\n===== Index on products.all_notes =====");
db.products.createIndex({ all_notes: 1 }, { name: "all_notes_idx" });
showStats(db.products.find({ all_notes: "oud" }).explain("executionStats"));

print("\nIndexes on orders:");
printjson(db.orders.getIndexes());
