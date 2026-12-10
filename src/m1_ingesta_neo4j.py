import os
from dotenv import load_dotenv
from neo4j import GraphDatabase

# Configuración de credenciales
load_dotenv()

URI = os.getenv("URI")
AUTH = (os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD"))

# Crear la instancia del driver
driver = GraphDatabase.driver(URI, auth=AUTH)

# Verificar que la conexión funciona correctamente
try:
    driver.verify_connectivity()
    print("Conexión exitosa a Neo4j")
except Exception as e:
    print(f"Error al conectar: {e}")

restricciones = [
    "CREATE CONSTRAINT wallet_unico IF NOT EXISTS FOR (w:Wallet) REQUIRE w.id IS UNIQUE",
    "CREATE CONSTRAINT exchange_unico IF NOT EXISTS FOR (e:Exchange) REQUIRE e.id IS UNIQUE",
]

for query in restricciones:
    driver.execute_query(query, database_="neo4j")

print("Restricciones creadas correctamente.")

driver.close()