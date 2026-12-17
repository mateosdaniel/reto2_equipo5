import os
from dotenv import load_dotenv
from neo4j import GraphDatabase
import pandas as pd
from pathlib import Path
import json

# Configuración de credenciales
load_dotenv()

URI = os.getenv("URI")
AUTH = (os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD"))

# Vacia la base de datos
def limpiar_bd(driver):
    driver.execute_query(
        "MATCH (n) DETACH DELETE n",
        database_="neo4j"
    )
    print("Base de datos limpiada correctamente.")

# Restricciones e índices
def crear_restricciones(driver):

    restricciones = [
        "CREATE CONSTRAINT wallet_unico IF NOT EXISTS FOR (w:Wallet) REQUIRE w.id IS UNIQUE",
        "CREATE CONSTRAINT exchange_unico IF NOT EXISTS FOR (e:Exchange) REQUIRE e.id IS UNIQUE",
        "CREATE INDEX transferencia_timestamp IF NOT EXISTS FOR ()-[r:TRANSFIERE]-() ON (r.timestamp)"
    ]

    for query in restricciones:
        driver.execute_query(query, database_="neo4j")

    print("Restricciones e índices creados correctamente.")

# Lee el archivo de nodos_carteras
def leer_carteras():
    ruta = Path(__file__).resolve().parent.parent / "data" / "data_test" / "nodos_carteras.csv"

    df = pd.read_csv(ruta)

    return df

# Limpia y normaliza los datos del archivo nodos_carteras
def limpiar_carteras(df):

    df["kyc"] = df["kyc"].astype(str).str.strip().str.lower().map({
        "true": True,
        "false": False
    })

    df["riesgo_previo"] = pd.to_numeric(
        df["riesgo_previo"], errors="coerce"
    ).fillna(0.0)

    df["pais_registro"] = df["pais_registro"].fillna("desconocido")

    return df

# Inserta los datos de nodos_carteras en la db
def insertar_carteras(driver, df, tam_lote=500):

    for tipo in ["Wallet", "Exchange"]:

        registros = df[df["tipo"] == tipo].to_dict("records")

        query = f"""
        UNWIND $lote AS fila
        MERGE (n:{tipo} {{id: fila.wallet_id}})
        SET n.kyc = fila.kyc,
            n.pais_registro = fila.pais_registro,
            n.riesgo_previo = fila.riesgo_previo
        """

        for i in range(0, len(registros), tam_lote):

            lote = registros[i:i + tam_lote]

            driver.execute_query(
                query,
                lote=lote,
                database_="neo4j"
            )

        print(f"Nodos {tipo} procesados: {len(registros)}")


# Lee el archivo de bloques_transacciones
def leer_transacciones():
    ruta = Path(__file__).resolve().parent.parent / "data" / "data_test" / "bloques_transacciones.json"

    with open(ruta, "r", encoding="utf-8") as archivo:
        bloques = json.load(archivo)

    transacciones = []

    for bloque in bloques:
        transacciones.extend(bloque["transacciones"])

    return transacciones

# Inserta los datos de bloques_transacciones en la db
def insertar_transacciones(driver, transacciones, tam_lote=1000):

    query = """
    UNWIND $lote AS fila

    MATCH (o {id: fila.origen})
    MATCH (d {id: fila.destino})

    MERGE (o)-[r:TRANSFIERE {tx_hash: fila.tx_hash}]->(d)

    SET r.monto_btc = fila.monto_btc,
        r.fee_btc = fila.fee_btc,
        r.timestamp = datetime(fila.timestamp),
        r.bloque_idx = fila.bloque_idx
    """

    for i in range(0, len(transacciones), tam_lote):

        lote = transacciones[i:i + tam_lote]

        driver.execute_query(
            query,
            lote=lote,
            database_="neo4j"
        )

    print(f"Transacciones procesadas: {len(transacciones)}")

if __name__ == "__main__":

    with GraphDatabase.driver(URI, auth=AUTH) as driver:

        driver.verify_connectivity()
        print("Conexión exitosa a Neo4j")

        limpiar_bd(driver)

        crear_restricciones(driver)

        df = leer_carteras()
        df = limpiar_carteras(df)
        insertar_carteras(driver, df)

        transacciones = leer_transacciones()
        insertar_transacciones(driver, transacciones)
