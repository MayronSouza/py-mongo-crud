import os
from dotenv import load_dotenv
from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

load_dotenv()

def create_mongo_client() -> AsyncMongoClient:
    uri = os.environ["MONGODB_URI"]
    return AsyncMongoClient(uri, serverSelectionTimeoutMS=5000)

def get_database(client: AsyncMongoClient) -> AsyncDatabase:
    db_name = os.getenv("MONGODB_DB", "app_basico")
    return client[db_name]