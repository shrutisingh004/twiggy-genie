"""One place to connect to the database."""
import os

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

load_dotenv()  # reads the .env file


def connect():
    # dict_row returns each row as a dictionary: row["name"] instead of row[1]
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row)
