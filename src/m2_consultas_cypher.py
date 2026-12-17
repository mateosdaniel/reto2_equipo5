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

# ------------------------------------------------------------------

# 2.2 Detección de smurfing
# Busca una cartera que reparte dinero entre muchas carteras "mula" que luego lo juntan todo en una misma cartera destino (para no llamar la atención con una transferencia grande).
def detectar_smurfing(driver, min_mulas=5):
    # La consulta en lenguaje Cypher
    query = """
    // Busca caminos de 2 saltos: origen "o" -> mula "m" -> destino "d"
    MATCH (o:Wallet)-[:TRANSFIERE]->(m:Wallet)-[:TRANSFIERE]->(d:Wallet)

    // Descarta casos raros: el origen y el destino deben ser distintos, y la mula no puede ser ni uno ni otro
    WHERE o <> d AND m <> o AND m <> d

    // Agrupa por pareja (origen, destino) y guarda la lista de mulas distintas que hay entre ellos
    WITH o, d, collect(DISTINCT m.id) AS mulas

    // Nos quedamos solo con las parejas que tengan al menos min_mulas mulas
    WHERE size(mulas) >= $min_mulas

    // Devolvemos: el origen, el destino, cuántas mulas hay y cuáles son
    RETURN o.id AS origen,
           d.id AS destino,
           size(mulas) AS num_mulas,
           mulas

    // Primero las parejas con más mulas
    ORDER BY num_mulas DESC
    """

    # Abre una sesión con Neo4j
    with driver.session() as session:
        # Lanza la consulta pasándole el mínimo de mulas
        result = session.run(query, min_mulas=min_mulas)
        # Convierte cada fila en un diccionario y devuelve la lista completa
        return [record.data() for record in result]


if __name__ == "__main__":
    # Se conecta a Neo4j (y se desconecta solo al terminar)
    with GraphDatabase.driver(URI, auth=AUTH) as driver:
        print("--- 2.1 Ciclos ---")
        # Recorre cada ciclo encontrado e imprime
        for ciclo in detectar_ciclos(driver):
            print(ciclo)

        print("--- 2.2 Smurfing ---")
        # Recorre cada patrón de smurfing encontrado e imprime
        for smurf in detectar_smurfing(driver):
            print(smurf)