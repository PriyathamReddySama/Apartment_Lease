from pymongo import MongoClient
from werkzeug.security import generate_password_hash

# Connect to your MongoDB Atlas cluster
client = MongoClient("mongodb+srv://Udayreddy:Udayreddy@cluster0.4otn1ml.mongodb.net/apartment-app")
db = client["apartment-app"]

# Define which passwords to update (email → plaintext password)
updates = {
    "admins": [
        {"email": "admin@admin.com", "password": "admin"},
    ],
    "managers": [
        {"email": "man1@man.com", "password": "man1@123"},
        {"email": "man2@man.com", "password": "man2@123"},
    ],
    "tenants": [
        {"email": "user1@user.com", "password": "user1"},
        {"email": "user2@user.com", "password": "user2"},
        {"email": "user5@user.com", "password": "user4"},

        
    ]
}

# Loop through and update password hashes
for collection_name, users in updates.items():
    collection = db[collection_name]
    for user in users:
        hashed_password = generate_password_hash(user["password"], method='pbkdf2:sha256')
        result = collection.update_one(
            {"email": user["email"]},
            {"$set": {"password": hashed_password}}
        )
        print(f"[{collection_name}] Updated {user['email']} — Matched: {result.matched_count}, Modified: {result.modified_count}")
