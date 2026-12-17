
import json
import os
import sys
from pathlib import Path

import pandas as pd
from neo4j import GraphDatabase

URI = os.getenv("URI", "bolt://localhost:7687")
USER = os.getenv("NEO4J_USER", "neo4j")
PASSWORD = os.getenv("NEO4J_PASSWORD", "P@ssw0rd")
DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")


def main():
    # Permite pasar "data_test", "data_forense" o una ruta completa.
    argumento = sys.argv[1] if len(sys.argv) > 1 else "data_test"
    carpeta = Path(argumento) if Path(argumento).is_dir() else Path("data") / argumento

    # 1. Leer los ficheros originales.
    nodos = pd.read_csv(
        carpeta / "nodos_carteras.csv",
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig",
    )
    for columna in nodos.columns:
        nodos[columna] = nodos[columna].str.strip()
    # Lee el JSON de bloques como texto y lo convierte a una lista de bloques.
    bloques = json.loads(
        (carpeta / "bloques_transacciones.json").read_text(encoding="utf-8")
    )
    # Recorre todos los bloques y junta sus transacciones en una sola tabla plana.
    transacciones = pd.DataFrame(
        [tx for bloque in bloques for tx in bloque["transacciones"]]
    )
    transacciones["monto_btc"] = pd.to_numeric(
        transacciones["monto_btc"], errors="coerce"
    )
    for columna in ("origen", "destino"):
        transacciones[columna] = transacciones[columna].astype(str).str.strip()

    # 2. Calcular lo esperado.
    ids = set(nodos["wallet_id"])
    tipos = nodos["tipo"].str.title()
    huerfanas = (
        ~transacciones["origen"].isin(ids)
        | ~transacciones["destino"].isin(ids)
    )
    total_huerfanas = int(huerfanas.sum())

    # 3. Consultar lo que hay realmente en Neo4j.
    driver = GraphDatabase.driver(URI, auth=(USER, PASSWORD))
    try:
        driver.verify_connectivity()

        def consulta(cypher):
            registros, _, _ = driver.execute_query(cypher, database_=DATABASE)
            return registros[0][0] if registros else 0

        real = {
            "Nodos": consulta("MATCH (n) RETURN count(n)"),
            "Wallet": consulta("MATCH (w:Wallet) RETURN count(w)"),
            "Exchange": consulta("MATCH (e:Exchange) RETURN count(e)"),
            "Relaciones": consulta(
                "MATCH ()-[r:TRANSFIERE]->() RETURN count(r)"
            ),
            "Suma BTC": consulta(
                "MATCH ()-[r:TRANSFIERE]->() "
                "RETURN coalesce(sum(r.monto_btc), 0.0)"
            ),
        }
    finally:
        driver.close()

    # 4. Comparar y mostrar el resultado.
    esperado = {
        "Nodos": len(nodos),
        "Wallet": int((tipos == "Wallet").sum()),
        "Exchange": int((tipos == "Exchange").sum()),
        "Relaciones": len(transacciones) - total_huerfanas,
        "Suma BTC": float(transacciones["monto_btc"].sum()),
        "Huérfanas": 0,
    }
    real["Huérfanas"] = total_huerfanas

    print(f"\nAUDITORÍA DE INTEGRIDAD - {carpeta}")
    ok = True
    for nombre in esperado:
        if nombre == "Suma BTC":
            bien = abs(esperado[nombre] - real[nombre]) < 1e-6
            valor_esperado = f"{esperado[nombre]:.6f}"
            valor_real = f"{real[nombre]:.6f}"
        else:
            bien = esperado[nombre] == real[nombre]
            valor_esperado = esperado[nombre]
            valor_real = real[nombre]

        ok = ok and bien
        estado = "OK" if bien else "FALLO"
        print(
            f"[{estado:5}] {nombre}: "
            f"esperado={valor_esperado} | real={valor_real}"
        )

    print("\nRESULTADO:", "AUDITORÍA CORRECTA" if ok else "AUDITORÍA CON INCIDENCIAS")


if __name__ == "__main__":
    main()
