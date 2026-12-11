import streamlit as st

def render_top_nav(show_links: bool = True):
    """Renders a clean top navigation bar and hides the default Streamlit sidebar."""
    
    st.markdown("""
        <style>
            /* Hide Streamlit default sidebar and header */
            [data-testid="stSidebar"] { display: none; }
            header { display: none; }
            
            /* Custom Top Nav Styling */
            .top-nav {
                display: flex;
                align-items: center;
                justify-content: space-between;
                background-color: #0B1120;
                padding: 0.85rem 1.5rem;
                border: 1px solid #1B2845;
                border-radius: 8px;
                margin-bottom: 1rem;
            }
            .nav-brand {
                font-weight: 800;
                font-size: 1.08rem;
                letter-spacing: -0.02em;
                color: #F8FAFC;
                display: flex;
                align-items: center;
                gap: 0.35rem;
            }
            .nav-brand span { color: #0082F0; }
            .status-dot {
                height: 8px;
                width: 8px;
                background-color: #00D084;
                border-radius: 50%;
                display: inline-block;
                box-shadow: 0 0 6px #00D084;
            }
            .sys-status {
                display: flex;
                align-items: center;
                gap: 0.45rem;
                font-size: 0.76rem;
                color: #8CA0BF;
                font-weight: 500;
            }
        </style>
    """, unsafe_allow_html=True)

    # Clean Top Brand Bar (no emoji clutter)
    st.markdown("""
        <div class="top-nav">
            <div class="nav-brand">Enterprise<span>Intelligence</span></div>
            <div class="sys-status">
                <span class="status-dot"></span> 
                System Online
            </div>
        </div>
    """, unsafe_allow_html=True)
    
    if show_links:
        col0, col1, col2, col3, col4, col5 = st.columns([0.8, 1.1, 1.1, 1.15, 1.0, 1.1])
        with col0:
            if st.button("Hub", use_container_width=True):
                st.switch_page("main.py")
        with col1:
            if st.button("Executive", use_container_width=True):
                st.switch_page("pages/1_Executive_Summary.py")
        with col2:
            if st.button("Forecast & ML", use_container_width=True):
                st.switch_page("pages/2_Forecasting_&_Anomalies.py")
        with col3:
            if st.button("Control Center", use_container_width=True):
                st.switch_page("pages/3_Data_Management.py")
        with col4:
            if st.button("AI Co-Pilot", use_container_width=True):
                st.switch_page("pages/4_AI_Co_Pilot.py")
        with col5:
            if st.button("Radio Suite", use_container_width=True):
                st.switch_page("pages/5_Radio_Network_Monitor.py")

        st.markdown("<div style='height:0.35rem;'></div>", unsafe_allow_html=True)
