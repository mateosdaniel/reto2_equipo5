import os
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")

URI = os.environ["URI"]
AUTH = (os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"])

# 2.1 Detección de ciclos de lavado
# Busca carteras que mandan dinero en círculos (lavado de dinero) y, tras pasar por otras 3-6 carteras, les vuelve al origen.
def detectar_ciclos(driver, min_monto=1.0, min_saltos=3, max_saltos=6):
    # Los saltos van dentro del texto de la consulta (Cypher no deja pasarlos como parámetro) y se convierten a entero para evitar que cuelen texto raro
    min_saltos, max_saltos = int(min_saltos), int(max_saltos)

    # Consulta Cypher (f-string para poder meter los saltos dentro)
    query = f"""
    MATCH p = (a:Wallet)-[:TRANSFIERE*{min_saltos}..{max_saltos}]->(a)
    WHERE all(r IN relationships(p) WHERE r.monto_btc > $min_monto)
      AND all(n IN nodes(p)[1..] WHERE single(m IN nodes(p)[1..] WHERE m = n))
      AND all(n IN nodes(p) WHERE a.id <= n.id)
    RETURN a.id AS origen,
           length(p) AS saltos,
           [n IN nodes(p) | n.id] AS ruta,
           reduce(total = 0.0, r IN relationships(p) | total + r.monto_btc) AS volumen_total
    ORDER BY volumen_total DESC
    """

    # Lanza la consulta y guarda las filas en "records"
    records, _, _ = driver.execute_query(query, min_monto=min_monto, database_="neo4j")
    # Devuelve la lista
    return records

# Muestra los ciclos por pantalla de forma legible (la función de arriba solo devuelve datos)
def mostrar_ciclos(ciclos):
    # Recorre cada ciclo encontrado
    for c in ciclos:
        print(f"Origen: {c['origen']}")
        print(f"Saltos: {c['saltos']}")
        # Une las carteras con flechas: A -> B -> C
        print(f"Ruta: {' -> '.join(c['ruta'])}")
        print(f"Volumen total: {c['volumen_total']} BTC")
        # Línea en blanco para separar ciclos
        print()

# ------------------------------------------------------------------

# 2.2 Detección de smurfing
# Busca una cartera que reparte dinero entre muchas carteras "mula" que luego lo juntan todo en una misma cartera destino (para no llamar la atención con una transferencia grande).
def detectar_smurfing(driver, min_mulas=5):
    # La consulta en lenguaje Cypher
    query = """
    MATCH (o:Wallet)-[:TRANSFIERE]->(m:Wallet)-[:TRANSFIERE]->(d:Wallet)
    WHERE o <> d AND m <> o AND m <> d
    WITH o, d, collect(DISTINCT m.id) AS mulas

    WHERE size(mulas) >= $min_mulas
    RETURN o.id AS origen,
           d.id AS destino,
           size(mulas) AS num_mulas,
           mulas

    ORDER BY num_mulas DESC
    """

    # Lanza la consulta y guarda las filas en "records"
    records, _, _ = driver.execute_query(query, min_mulas=min_mulas, database_="neo4j")
    # Devuelve la lista
    return records

# Muestra los casos de smurfing por pantalla de forma legible
def mostrar_smurfing(casos):
    # Recorre cada caso encontrado
    for s in casos:
        print(f"Origen: {s['origen']}")
        print(f"Destino: {s['destino']}")
        print(f"Número de mulas: {s['num_mulas']}")
        print(f"Mulas: {', '.join(s['mulas'])}")
        # Línea en blanco para separar casos
        print()

if __name__ == "__main__":
    # Se conecta a Neo4j (y se desconecta solo al terminar el bloque "with")
    with GraphDatabase.driver(URI, auth=AUTH) as driver:
        # Comprueba que la conexión funciona; si falla, para aquí con el error
        driver.verify_connectivity()
        print("Conexión exitosa a Neo4j\n")

        print("--- 2.1 Ciclos de lavado ---")
        mostrar_ciclos(detectar_ciclos(driver))

        print("--- 2.2 Smurfing ---")
        mostrar_smurfing(detectar_smurfing(driver))