// 06_verify_mongo.js
// Checks the reviews collection in MongoDB and shows example queries.
// Run:  mongosh --quiet 06_verify_mongo.js > verify_mongo.txt
// (Atlas: mongosh "<connection string>" --quiet 06_verify_mongo.js > verify_mongo.txt)

const r = db.getSiblingDB("airbnb").reviews;

print("1. document count (expected 999,099):");
print(r.countDocuments({}));

print("\n2. one example document:");
printjson(r.findOne({}, { comments: 1, listing_id: 1, review_date: 1, word_count: 1, listing: 1 }));

print("\n3. indexes:");
printjson(r.getIndexes().map(i => i.name));

print("\n4. date range (expected 2009-05-25 to 2026-09-14):");
printjson(r.aggregate([
  { $group: { _id: null, first: { $min: "$review_date" }, last: { $max: "$review_date" } } }
]).toArray());

print("\n5. number of listings with reviews (expected 21,804):");
printjson(r.aggregate([{ $group: { _id: "$listing_id" } }, { $count: "listings" }]).toArray());

print("\n6. latest 3 reviews for one listing (uses listing_id + review_date index):");
printjson(r.find({ listing_id: 2539 }, { review_date: 1, comments: 1, _id: 0 })
  .sort({ review_date: -1 }).limit(3).toArray());

print("\n7. reviews per borough in 2026:");
printjson(r.aggregate([
  { $match: { review_date: { $gte: ISODate("2026-01-01") } } },
  { $group: { _id: "$listing.borough", reviews: { $sum: 1 } } },
  { $sort: { reviews: -1 } }
]).toArray());

print("\n8. text search: reviews in Williamsburg that mention noise:");
printjson(r.find({ $text: { $search: "noise noisy loud" }, "listing.neighbourhood": "Williamsburg" },
  { listing_id: 1, comments: 1, _id: 0 }).limit(3).toArray());

print("\n9. the listing query uses an index (look for IXSCAN, not COLLSCAN):");
const plan = r.find({ listing_id: 2539 }).sort({ review_date: -1 }).explain();
print(JSON.stringify(plan.queryPlanner.winningPlan).includes("IXSCAN") ? "IXSCAN (index used)" : "COLLSCAN (no index)");
