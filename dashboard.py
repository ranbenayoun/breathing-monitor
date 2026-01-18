import dash
from dash import dcc, html, Output, Input
import plotly.graph_objs as go
import requests
import datetime
import time

app = dash.Dash(__name__)
server = app.server

app.layout = html.Div([
    html.H2("Live Breathing Monitor", style={"textAlign": "center"}),
    html.Div([
        html.Img(
            id="video-feed",
            src="http://localhost:8000/video_feed",
            style={
                "width": "100%",
                "maxWidth": "600px",
                "borderRadius": "16px",
                "boxShadow": "0 4px 24px #0002",
                "transform": "rotate(90deg)",
                "transition": "transform 0.2s"
            }
        ),
    ], style={"display": "flex", "justifyContent": "center", "marginBottom": 30}),
    html.Div([
        dcc.Graph(id="movement-graph", config={"displayModeBar": False, "responsive": True}),
        dcc.Graph(id="bpm-graph", config={"displayModeBar": False, "responsive": True}),
    ], style={"display": "flex", "gap": "32px", "justifyContent": "center"}),
    html.Div([
        html.H4("Breaths per Minute (Last 12 Hours)", style={"marginTop": 40}),
        dcc.Graph(id="bpm-history-graph", config={"displayModeBar": False, "responsive": True}),
    ], style={"maxWidth": "900px", "margin": "auto"}),
    dcc.Interval(id="interval-component", interval=500, n_intervals=0),  # Refresh every 0.5 seconds for live feel
    dcc.Interval(id="bpm-history-interval", interval=600000, n_intervals=0)  # 10 minutes
], style={"fontFamily": "'Segoe UI', 'Roboto', 'Arial', sans-serif", "background": "#f7f9fa", "padding": 24})

@app.callback(
    Output("movement-graph", "figure"),
    Output("bpm-graph", "figure"),
    Input("interval-component", "n_intervals")
)
def update_live_graphs(n):
    try:
        from concurrent.futures import ThreadPoolExecutor
        urls = [
            "http://localhost:8000/api/movement",
            "http://localhost:8000/api/bpm"
        ]
        def fetch(url):
            try:
                return requests.get(url, timeout=2).json()
            except Exception:
                return {"time": [], "movement": []} if "movement" in url else {"time": [], "bpm": []}
        with ThreadPoolExecutor() as executor:
            movement, bpm = executor.map(fetch, urls)

        # Movement graph (relative time)
        if not movement["time"] or not movement["movement"] or all(v == 0 for v in movement["movement"]):
            fig1 = go.Figure()
            fig1.update_layout(title="No movement data", height=300, template="plotly_white")
        else:
            fig1 = go.Figure(go.Scatter(x=movement["time"], y=movement["movement"], mode="lines", line=dict(color="#0074D9")))
            fig1.update_layout(title="Movement", margin=dict(l=20, r=20, t=40, b=20), height=300, template="plotly_white", xaxis_title="Seconds", yaxis_title="Movement")

        # BPM graph (relative time)
        if not bpm["time"] or not bpm["bpm"] or all(v == 0 for v in bpm["bpm"]):
            fig2 = go.Figure()
            fig2.update_layout(title="No BPM data", height=300, template="plotly_white")
        else:
            fig2 = go.Figure(go.Scatter(x=bpm["time"], y=bpm["bpm"], mode="lines", line=dict(color="#FF4136")))
            fig2.update_layout(title="Breaths per Minute", margin=dict(l=20, r=20, t=40, b=20), height=300, template="plotly_white", xaxis_title="Seconds", yaxis_title="BPM")

        return fig1, fig2
    except Exception as e:
        print("Graph update error:", e)
        msg = f"API error: {e}"
        fig_empty = go.Figure()
        fig_empty.update_layout(title=msg, margin=dict(l=20, r=20, t=40, b=20), height=300, template="plotly_white")
        return fig_empty, fig_empty


# BPM history graph updates every 10 minutes
@app.callback(
    Output("bpm-history-graph", "figure"),
    Input("bpm-history-interval", "n_intervals")
)
def update_bpm_history_graph(n):
    try:
        resp = requests.get("http://localhost:8000/api/bpm_history", timeout=5)
        bpm_hist = resp.json()
        if not bpm_hist["time"] or not bpm_hist["bpm"] or all(v == 0 for v in bpm_hist["bpm"]):
            fig3 = go.Figure()
            fig3.update_layout(title="No BPM history data", height=300, template="plotly_white")
        else:
            times = bpm_hist["time"]
            if times and max(times) < 10**8:
                now = time.time()
                offset = now - max(times)
                times = [t + offset for t in times]
            times_dt = [datetime.datetime.fromtimestamp(t) for t in times]
            fig3 = go.Figure(go.Scatter(x=times_dt, y=bpm_hist["bpm"], mode="lines", line=dict(color="#2ECC40")))
            fig3.update_layout(title="BPM (12h)", margin=dict(l=20, r=20, t=40, b=20), height=300, template="plotly_white", xaxis_title="Time", yaxis_title="BPM")
        return fig3
    except Exception as e:
        print("BPM history update error:", e)
        msg = f"API error: {e}"
        fig_empty = go.Figure()
        fig_empty.update_layout(title=msg, margin=dict(l=20, r=20, t=40, b=20), height=300, template="plotly_white")
        return fig_empty

if __name__ == "__main__":
    app.run(debug=True, port=8050)
