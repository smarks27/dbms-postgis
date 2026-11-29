import geopandas as gpd
from sqlalchemy import create_engine
import psycopg

# Enable PostGIS extension in the database
with psycopg.connect(
    host="localhost",
    port=5432,
    dbname="richmond",
    user="postgres",
    password="postgres"
) as conn:
    conn.execute("CREATE EXTENSION IF NOT EXISTS postgis;")

engine = create_engine(
    "postgresql+psycopg://postgres:postgres@localhost:5432/richmond"
)

boundary = gpd.read_file("richmond.gpkg", layer="boundary")
libraries = gpd.read_file("richmond.gpkg", layer="libraries")
block_groups = gpd.read_file("richmond.gpkg", layer="block_groups")
buildings = gpd.read_file("richmond.gpkg", layer="buildings")
population = gpd.read_file("richmond.gpkg", layer="population")

datasets = [boundary, libraries, block_groups, buildings, population]

overwrite = False
def load_data_to_postgis(gdf, table_name):
    if not overwrite:
        try:
            gdf.to_postgis(
                name=table_name,
                con=engine, 
                schema="public", 
                if_exists="fail", 
                index=False
            )
        except Exception as e:
            print("Table already exists. Skipping load for table:", table_name)
    else:
        gdf.to_postgis(
            name=table_name,
            con=engine, 
            schema="public", 
            if_exists="replace", 
            index=False
        )

# Load GeoPackage layers into Postgres
for dataset, table_name in zip(datasets, ["boundary", "libraries", "block_groups", "buildings", "population"]):
    load_data_to_postgis(dataset, table_name)
