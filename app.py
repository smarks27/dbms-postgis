import streamlit as st
import folium
from streamlit_folium import st_folium
from branca.element import MacroElement, Template
import argparse
import geopandas as gpd
from sqlalchemy import create_engine
from streamlit_ace import st_ace
import branca.colormap as cm
from matplotlib import colormaps
from matplotlib.colors import to_hex
from matplotlib.colors import to_hex, to_rgb

parser = argparse.ArgumentParser(description="Load GeoPackage into PostGIS database")
parser.add_argument("-H", "--host", type=str, required=True, help="Database host")
parser.add_argument("-p", "--port", type=int, required=True, help="Database port")
parser.add_argument("-d", "--dbname", type=str, required=True, help="Database name")
parser.add_argument("-U", "--user", type=str, required=True, help="Database user")
parser.add_argument("-P", "--password", type=str, required=True, help="Database password")

args = parser.parse_args()

engine = create_engine(
    f"postgresql+psycopg://{args.user}:{args.password}@{args.host}:{args.port}/{args.dbname}"
)

st.set_page_config(
    page_title = "PostGIS Demo",
    layout = "wide"
)

st.markdown("""
    <style>
        [data-testid="stMainBlockContainer"] {
            padding-top: 1rem;
            padding-bottom: 1rem;
        }

        [data-testid="stHeader"] {
            display: none;
        }
    </style>
""", unsafe_allow_html=True)

st.header("PostGIS Demo")

if "gdf" not in st.session_state:
    st.session_state.gdf = None

if "executed_selection" not in st.session_state:
    st.session_state.executed_selection = None

@st.cache_data
def load_initial_layers():
    block_groups = gpd.read_postgis(
        "SELECT * FROM block_groups",
        con=engine,
        geom_col="geometry"
    ).to_crs(epsg=4326)

    libraries = gpd.read_postgis(
        "SELECT * FROM libraries",
        con=engine,
        geom_col="geometry"
    ).to_crs(epsg=4326)

    boundary = gpd.read_postgis(
        "SELECT * FROM boundary",
        con=engine,
        geom_col="geometry"
    ).to_crs(epsg=4326)

    return block_groups, libraries, boundary

max_population = 1

if st.session_state.gdf is not None and not st.session_state.gdf.empty:
    if "pop_served" in st.session_state.gdf.columns:
        max_population = max(float(st.session_state.gdf["pop_served"].max()), 1)

# def polygon_style(feature):
#     if executed_selection == "Libraries by Population Served":
#         population = float(feature["properties"].get("pop_served") or 0)

#         return {
#             "radius": 25 * (population / max_population) ** 0.5,
#             "fillColor": "#3182bd",
#             "color": "#08519c",
#             "weight": 1.5,
#             "fillOpacity": 0.7
#         }
#     if feature["geometry"]["type"] not in ["Polygon", "MultiPolygon"]:
#         return {}

#     selection = st.session_state.executed_selection
#     props = feature["properties"]

#     style = {
#         "color": "#3388ff",
#         "weight": 1,
#         "fillOpacity": 0.3
#     }

#     if selection == "Nearest Library to Each Block Group":
#         style["fillColor"] = "#3388ff"

#     elif selection == "City Area Beyond Library Distance":
#         style["fillColor"] = "#e74c3c"

#     elif selection == "Block Groups Within Library Distance":
#         style["fillColor"] = "#2ecc71"

#     elif selection == "Block Groups by Residential Building Density":
#         density = props.get("residential_density", 0) or 0

#         if density > 20:
#             style["fillColor"] = "#08519c"
#         elif density > 10:
#             style["fillColor"] = "#3182bd"
#         elif density > 5:
#             style["fillColor"] = "#6baed6"
#         else:
#             style["fillColor"] = "#c6dbef"

#     return style


def darken(color, factor=0.65):
    return to_hex([c * factor for c in to_rgb(color)])

block_groups, libraries, boundary = load_initial_layers()

if "gdf" not in st.session_state:
    st.session_state.gdf = None

col1, col2 = st.columns(2)
with col2:
    with st.container(border = True, height = 175):
        selection = st.radio(
            "**Select a spatial query**",
            [
                "Nearest Library to Each Block Group",
                "City Area Beyond Library Distance",
                "Block Groups Within Library Distance",
                "Libraries by Population Served",
                "Block Groups by Residential Building Density"
            ]
        )
        if selection == "Nearest Library to Each Block Group":
            query = """
SELECT 
    b."GEOIDFQ" AS geoid,
    b.geometry AS geometry,
    l."Name" AS library
FROM 
    block_groups b
CROSS JOIN LATERAL (
    SELECT l.geometry, l."Name"
    FROM libraries l
    ORDER BY l.geometry <-> ST_Centroid(b.geometry)
    LIMIT 1
) l; """
        elif selection == "City Area Beyond Library Distance":
            query = """
SELECT 
    (100 - ((ST_Area(lz_in_bounds.clipped) / ST_Area(bounds.geometry)) * 100)) AS pct_outside,
    ST_Difference(bounds.geometry, lz_in_bounds.clipped) AS geometry
FROM (
    SELECT ST_Intersection(lz.geometry, b.geometry) AS clipped
    FROM boundary AS b
    CROSS JOIN (
        SELECT ST_Union(ST_Buffer(geometry, 1 * 5280)) AS geometry
        FROM libraries
    ) AS lz
    WHERE ST_Intersects(b.geometry, lz.geometry)
) AS lz_in_bounds, boundary AS bounds;"""
        elif selection == "Block Groups Within Library Distance":
            query = """
SELECT DISTINCT ON (b."GEOIDFQ")
    b."GEOIDFQ" AS geoid,
    b.geometry AS geometry,
    l."Name" AS library,
    ST_Distance(ST_Centroid(b.geometry), l.geometry) ::BIGINT AS dist_ft
FROM block_groups AS b
JOIN libraries l
    ON ST_DWithin(ST_Centroid(b.geometry), l.geometry, 5280 * 1)
ORDER BY b."GEOIDFQ", ST_Distance(ST_Centroid(b.geometry), l.geometry);"""
        elif selection == "Libraries by Population Served":
            query = """
SELECT
    l.name AS name,
    SUM(b.population) AS pop_served,
    l.geometry AS geometry
FROM (
    SELECT
        b."GEOIDFQ" AS geoid, 
        p."Population" AS population,
        b.geometry AS geometry
    FROM block_groups b
    JOIN population p ON (b."GEOIDFQ" = p."GEOID")
) AS b
CROSS JOIN LATERAL (
    SELECT 
        l."Name" AS name,
        l.geometry AS geometry
    FROM libraries l
    ORDER BY l.geometry <-> ST_Centroid(b.geometry)
    LIMIT 1
) l
GROUP BY l.name, l.geometry
ORDER BY pop_served DESC;"""
        elif selection == "Block Groups by Residential Building Density":
            query = """
WITH residential AS (
    SELECT r.geometry AS footprint
    FROM buildings r
    WHERE "OCC_CLS" = 'Residential'
)

SELECT 
    geoid,
    (residential_area / ST_Area(geometry)) * 100 AS residential_density,
    geometry
FROM (
    SELECT 
        b."GEOIDFQ" AS geoid,
        COALESCE(SUM(ST_Area(r.footprint)), 0) AS residential_area,
        b.geometry AS geometry
    FROM block_groups b
    LEFT JOIN residential r ON ST_Contains(b.geometry, r.footprint)
    GROUP BY b."GEOIDFQ", b.geometry
)
ORDER BY residential_density DESC;"""

    with st.container(border = True, height = 250):
        st.markdown("**Query Used**")

        active_tab = st.segmented_control(
            "Query Mode", 
            ["Solution", "Practice"], 
            default = "Solution",
            label_visibility = "collapsed"
        )

        if active_tab == "Solution":
            st.code(query)
        elif active_tab == "Practice":
            custom_query = st_ace(
                value="-- Enter your SQL query here",
                language="sql",
                theme="chrome",
                height=250,
                font_size=13,
                show_gutter=True,
                auto_update=True,
                key="sql_editor"
            )

    button_col1, button_col2 = st.columns(2)

    with button_col1:
        execute = st.button(
            "Execute Query",
            type="primary",
            use_container_width=True
        )

    with button_col2:
        if st.button("Reset", use_container_width=True):
            st.session_state.gdf = None
            st.session_state.executed_selection = None
            st.rerun()

    if execute:
        query_to_execute = custom_query if active_tab == "Practice" else query

        try:
            gdf = gpd.read_postgis(
                query_to_execute,
                con=engine,
                geom_col="geometry"
            )

            st.session_state.gdf = gdf.to_crs(epsg=4326)
            st.session_state.executed_selection = selection
            st.toast("Query executed successfully!", icon="✅")            

        except Exception as e:
            st.error(str(e))
with col1:
    m = folium.Map(
        location=[37.54, -77.44],
        zoom_start=11,
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        attr="Esri",
        attribution_control=True
    )

    m.get_root().header.add_child(folium.Element("""
    <style>
    .vertical-tooltip tr {
        display: block !important;
        margin-bottom: 6px;
    }
    .vertical-tooltip th,
    .vertical-tooltip td {
        display: block !important;
        text-align: left !important;
        padding: 0 !important;
    }
    .vertical-tooltip tr:last-child {
        margin-bottom: 0;
    }
    </style>
    """))
    
    folium.map.CustomPane(
        "boundary_pane",
        z_index=650,
        pointer_events=False
    ).add_to(m)

    folium.GeoJson(
        boundary.to_json(default=str),
        name="City Boundary",
        pane="boundary_pane",
        style_function=lambda feature: {
            "color": "#333333",
            "weight": 2,
            "fill": False,
            "dashArray": "5, 5"
        }
    ).add_to(m)

    fg = folium.FeatureGroup(name="Map Data")

    point_marker = folium.CircleMarker(
        radius=6,
        color="#333333",
        weight=1,
        fill=True,
        fill_color="#e74c3c",
        fill_opacity=1
    )

    gdf = st.session_state.gdf
    executed_selection = st.session_state.executed_selection
    color_scale = None

    library_colors = {}

    max_population = 1

    if gdf is not None and not gdf.empty:
        if "pop_served" in gdf.columns:
            values = gdf["pop_served"].dropna()

            if not values.empty:
                max_population = max(float(values.max()), 1)
    
    if gdf is not None and not gdf.empty:
        if (
            executed_selection == "Block Groups by Residential Building Density"
            and "residential_density" in gdf.columns
        ):
            values = gdf["residential_density"].dropna()

            if not values.empty and values.min() < values.max():
                color_scale = cm.linear.YlOrRd_09.scale(
                    values.min(),
                    values.max()
                ).to_step(5)

                color_scale.caption = "Residential Building Density (%)"

        elif (
            executed_selection == "Nearest Library to Each Block Group"
            and "library" in gdf.columns
        ):
            names = sorted(gdf["library"].dropna().unique())

            palette = colormaps["tab20"].resampled(len(names)) if len(names) else None

            library_colors = {
                name: to_hex(palette(i))
                for i, name in enumerate(names)
            }

    def polygon_style(feature):
        props = feature["properties"]
        geom_type = feature["geometry"]["type"]

        # Proportional symbols
        if (
            executed_selection == "Libraries by Population Served"
            and geom_type in ["Point", "MultiPoint"]
            and "pop_served" in props
        ):
            population = float(props.get("pop_served") or 0)

            return {
                "radius": 15 * (population / max_population) ** 0.5,
                "fillColor": "#3182bd",
                "color": "#08519c",
                "weight": 1.5,
                "fillOpacity": 0.7
            }

        if geom_type not in ["Polygon", "MultiPolygon"]:
            return {}

        style = {
            "color": "#555555",
            "weight": 1,
            "fillColor": "#3388ff",
            "fillOpacity": 0.3
        }

        # Unique value symbology
        if executed_selection == "Nearest Library to Each Block Group":
            style["fillColor"] = library_colors.get(
                props.get("library"), "#cccccc"
            )
            style["fillOpacity"] = 0.7

        # Single symbol
        elif executed_selection == "City Area Beyond Library Distance":
            style["fillColor"] = "#e74c3c"

        elif executed_selection == "Block Groups Within Library Distance":
            style["fillColor"] = "#2ecc71"

        # Graduated colors
        elif executed_selection == "Block Groups by Residential Building Density":
            density = props.get("residential_density")

            if color_scale is not None and density is not None:
                style["fillColor"] = color_scale(float(density))
                style["fillOpacity"] = 0.7

        return style

    if gdf is None:
        folium.GeoJson(
            block_groups.to_json(default=str),
            style_function=polygon_style
        ).add_to(fg)

        folium.GeoJson(
            libraries.to_json(default=str),
            marker=point_marker,
            tooltip=folium.GeoJsonTooltip(
                fields=["Name"],
                aliases=["Library"],
                class_name="vertical-tooltip"
            )
        ).add_to(fg)

    elif not gdf.empty:
        tooltip_config = {
            "Nearest Library to Each Block Group": (
                ["library"],
                ["Nearest Library"]
            ),
            "City Area Beyond Library Distance": (
                ["pct_outside"],
                ["Percentage Outside"]
            ),
            "Block Groups Within Library Distance": (
                ["library", "dist_ft"],
                ["Nearest Library", "Distance (ft)"]
            ),
            "Libraries by Population Served": (
                ["name", "pop_served"],
                ["Library", "Population Served"]
            ),
            "Block Groups by Residential Building Density": (
                ["residential_density"],
                ["Residential Density (%)"]
            )
        }

        fields, aliases = tooltip_config.get(
            executed_selection, ([], [])
        )

        available = [
            (field, alias)
            for field, alias in zip(fields, aliases)
            if field in gdf.columns
        ]

        folium.GeoJson(
            gdf.to_json(default=str),
            marker=point_marker,
            style_function=polygon_style,
            tooltip=folium.GeoJsonTooltip(
                fields=[field for field, alias in available],
                aliases=[alias for field, alias in available],
                localize=True,
                class_name="vertical-tooltip"
            ) if available else None
        ).add_to(fg)

        if executed_selection == "Nearest Library to Each Block Group":
            folium.GeoJson(
                libraries.to_json(default=str),
                marker=point_marker,
                style_function=lambda feature: {
                    "fillColor": darken(
                        library_colors.get(
                            feature["properties"]["Name"], "#cccccc"
                        )
                    ),
                    "color": "#222222",
                    "weight": 1.5,
                    "fillOpacity": 1
                },
                tooltip=folium.GeoJsonTooltip(
                    fields=["Name"],
                    aliases=["Library"],
                    class_name="vertical-tooltip"
                )
            ).add_to(fg)

        elif executed_selection == "Block Groups Within Library Distance":
            folium.GeoJson(
                libraries.to_json(default=str),
                marker=point_marker,
                style_function=lambda feature: {
                    "fillColor": "#196f3d",
                    "color": "#222222",
                    "weight": 1.5,
                    "fillOpacity": 1
                },
                tooltip=folium.GeoJsonTooltip(
                    fields=["Name"],
                    aliases=["Library"],
                    class_name="vertical-tooltip"
                )
            ).add_to(fg)

    macro = MacroElement()
    macro._template = Template("""
        {% macro script(this, kwargs) %}
            {{ this._parent.get_name() }}.attributionControl.setPrefix(false);
        {% endmacro %}
    """)

    m.add_child(macro)

    minx, miny, maxx, maxy = boundary.total_bounds

    center = [
        (miny + maxy) / 2,
        (minx + maxx) / 2
    ]

    st_folium(
        m,
        use_container_width=True,
        height=500,
        key="main_map",
        feature_group_to_add=fg,
        center=center,
        returned_objects=[]
    )