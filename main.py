import streamlit as st
import folium
from streamlit_folium import st_folium
from branca.element import MacroElement, Template

st.set_page_config(
    page_title = "PostGIS Demo",
    layout = "wide"
)

st.markdown("""
    <style>
        .block-container {
            padding-top: 2rem;
            padding-bottom: 2rem;
        }
    </style>
""", unsafe_allow_html=True)

tab1, tab2 = st.tabs(["Point Features", "Polygon Features"])

with tab1:
    col1, col2 = st.columns(2)
    with col1:
        m = folium.Map(
            location = [35.6, -82.55],
            zoom_start = 11,
            tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
            attr="Esri",
            attribution_control=True
        )
        
        macro = MacroElement()
        macro._template = Template("""
            {% macro script(this, kwargs) %}
                {{ this._parent.get_name() }}.attributionControl.setPrefix(false);
            {% endmacro %}
        """)

        m.add_child(macro)

        folium.Marker(
            location = [35.6, -82.55],
            popup = "Marker 1",
            tooltip = "Click for more info"
        ).add_to(m)
        st_folium(m, use_container_width = True, height = 500)
    with col2:
        with st.container(border = True, height = 250):
            sub_tab1, sub_tab2, sub_tab3 = st.tabs(["Nearest Library", "Top N Farthest Distance to Library", "Libraries by Population Served"])
            with sub_tab1:
                st.write("Content for Tab 1")
            with sub_tab2:
                st.write("Content for Tab 2")
            with sub_tab3:
                st.write("Content for Tab 3")
        with st.container(border = True, height = 250):
            st.markdown("#### Query Used")

with tab2:
    st.header("Polygon Features")
    st.write("Content")
