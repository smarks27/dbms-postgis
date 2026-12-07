import geopandas as gpd
from sqlalchemy import create_engine
import psycopg
import argparse
import pandas as pd

parser = argparse.ArgumentParser(description="Load GeoPackage into PostGIS database")
parser.add_argument("-H", "--host", type=str, required=True, help="Database host")
parser.add_argument("-p", "--port", type=int, required=True, help="Database port")
parser.add_argument("-d", "--dbname", type=str, required=True, help="Database name")
parser.add_argument("-U", "--user", type=str, required=True, help="Database user")
parser.add_argument("-P", "--password", type=str, required=True, help="Database password")

args = parser.parse_args()

# Enable PostGIS extension in the database
with psycopg.connect(
    host=args.host,
    port=args.port,
    dbname=args.dbname,
    user=args.user,
    password=args.password
) as conn:
    conn.execute("CREATE EXTENSION IF NOT EXISTS postgis;")

engine = create_engine(
    f"postgresql+psycopg://{args.user}:{args.password}@{args.host}:{args.port}/{args.dbname}"
)

boundary = gpd.read_file("richmond.gpkg", layer="boundary")
libraries = gpd.read_file("richmond.gpkg", layer="libraries")
block_groups = gpd.read_file("richmond.gpkg", layer="block_groups")
buildings = gpd.read_file("richmond.gpkg", layer="buildings")
population = gpd.read_file("richmond.gpkg", layer="population")

spatial_datasets = [boundary, libraries, block_groups, buildings]
non_spatial_datasets = [population]

overwrite = False
def load_spatial_data_to_postgis(gdf, table_name):
    if not overwrite:
        try:
            print("Attempting to load spatial table:", table_name)
            gdf.to_postgis(
                name=table_name,
                con=engine, 
                schema="public", 
                if_exists="fail", 
                index=False
            )
            print("Successfully loaded spatial table:", table_name)
        except Exception as e:
            print("Spatial table already exists. Skipping load for table:", table_name)
    else:
        print("Attempting to load spatial table:", table_name)
        gdf.to_postgis(
            name=table_name,
            con=engine, 
            schema="public", 
            if_exists="replace", 
            index=False
        )
        print("Successfully loaded spatial table:", table_name)

def load_non_spatial_data_to_postgis(df, table_name):
    df.to_sql(name=table_name, con=engine, schema="public", if_exists="replace", index=False)
    print("Successfully loaded non-spatial table:", table_name)

# Load GeoPackage layers into Postgres
for dataset, table_name in zip(spatial_datasets, ["boundary", "libraries", "block_groups", "buildings"]):
    load_spatial_data_to_postgis(dataset, table_name)

for dataset, table_name in zip(non_spatial_datasets, ["population"]):
    load_non_spatial_data_to_postgis(dataset, table_name)