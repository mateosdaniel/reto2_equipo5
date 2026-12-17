import os
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")

URI = os.environ["URI"]
AUTH = (os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"])

# 2.1 Detección de ciclos de lavado
# Busca carteras que mandan dinero y, tras pasar por otras 3-6 carteras, les vuelve al origen (dando vueltas para esconder el rastro).
def detectar_ciclos(driver, min_monto=1.0, min_saltos=3, max_saltos=6):
    # Los saltos van dentro del texto de la consulta (Cypher no deja pasarlos como parámetro) y se convierten a entero para evitar que cuelen texto raro
    min_saltos, max_saltos = int(min_saltos), int(max_saltos)

    # Consulta Cypher (f-string para poder meter los saltos dentro)
    query = f"""
    MATCH p = (a:Wallet)-[:TRANSFIERE*{min_saltos}..{max_saltos}]->(a)
    WHERE all(r IN relationships(p) WHERE r.monto_btc >= $min_monto)
      AND all(n IN nodes(p)[1..] WHERE single(m IN nodes(p)[1..] WHERE m = n))
      AND all(n IN nodes(p) WHERE a.id <= n.id)
    RETURN a.id AS origen,
           length(p) AS saltos,
           [n IN nodes(p) | n.id] AS ruta,
           reduce(total = 0.0, r IN relationships(p) | total + r.monto_btc) AS volumen_total
    ORDER BY volumen_total DESC
    """

    # Abre una sesión con Neo4j y la cierra sola al terminar
    with driver.session() as session:
        result = session.run(query, min_monto=min_monto)
        return [record.data() for record in result]


if __name__ == "__main__":
    # Se conecta a Neo4j y cierra la conexión sola al terminar
    with GraphDatabase.driver(URI, auth=AUTH) as driver:
        # Recorre los ciclos encontrados y los imprime
        for ciclo in detectar_ciclos(driver):
            print(ciclo)