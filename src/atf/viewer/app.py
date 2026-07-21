import os
import sys
import html
import argparse
import streamlit as st
from pathlib import Path
from typing import Optional, List, Dict
from datetime import datetime

from atf.core.bundle import ATFBundleManager
from atf.core.models import ThreadBundle, Event

# Set premium styling
st.set_page_config(
    page_title="ATF Explorer",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Dark mode premium styling
st.markdown("""
<style>
    html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"], [data-testid="stSidebar"] {
        background-color: #0e1117 !important;
        color: #c9d1d9;
    }
    .main-header {
        font-family: 'Outfit', 'Inter', sans-serif;
        background: linear-gradient(90deg, #1f6feb 0%, #11a685 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-weight: 800;
        font-size: 2.8rem;
        margin-bottom: 0.5rem;
    }
    .sub-header {
        font-size: 1.1rem;
        color: #8b949e;
        margin-bottom: 2rem;
    }
    .metric-card {
        background-color: #161b22;
        border: 1px solid #30363d;
        border-radius: 8px;
        padding: 15px;
        margin-bottom: 10px;
    }
    .user-msg {
        background-color: #1f6feb22;
        border-left: 4px solid #1f6feb;
        padding: 12px 16px;
        border-radius: 4px;
        margin-bottom: 12px;
    }
    .assistant-msg {
        background-color: #23863611;
        border-left: 4px solid #238636;
        padding: 12px 16px;
        border-radius: 4px;
        margin-bottom: 12px;
    }
    .system-msg {
        background-color: #161b22;
        border-left: 4px solid #8b949e;
        padding: 10px 14px;
        border-radius: 4px;
        margin-bottom: 12px;
        color: #8b949e;
    }
    .tool-box {
        background-color: #0d1117;
        border: 1px dashed #30363d;
        padding: 10px 14px;
        border-radius: 4px;
        margin-bottom: 12px;
        font-family: monospace;
    }
</style>
""", unsafe_allow_html=True)

# Parse command line arguments if passed from CLI
@st.cache_resource
def get_cli_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-path", type=str, default=None)
    args, _ = parser.parse_known_args()
    return args

cli_args = get_cli_args()

# Main Title
st.markdown("<h1 class='main-header'>Agent Thread Format (ATF) Explorer</h1>", unsafe_allow_html=True)
st.markdown("<p class='sub-header'>O visualizador universal e portátil para sessões de coding agents locais.</p>", unsafe_allow_html=True)

# Sidebar - Load Bundle
st.sidebar.header("📂 Carregar Sessão")

# Check if pre-loaded from CLI
default_path = cli_args.bundle_path if (cli_args and cli_args.bundle_path) else "test_cli.atf"

load_mode = st.sidebar.radio("Modo de Carregamento", ["Arquivo Local", "Upload (.atf)"])

bundle: Optional[ThreadBundle] = None
bundle_path: Optional[str] = None

if load_mode == "Arquivo Local":
    input_path = st.sidebar.text_input("Caminho do arquivo local:", default_path)
    if os.path.exists(input_path):
        bundle_path = input_path
        try:
            bundle = ATFBundleManager.load(bundle_path)
            st.sidebar.success("Arquivo carregado com sucesso!")
        except Exception as e:
            st.sidebar.error(f"Erro ao carregar: {str(e)}")
    else:
        st.sidebar.warning(f"Arquivo {input_path} não encontrado.")
else:
    uploaded_file = st.sidebar.file_uploader("Escolha um arquivo .atf", type=["atf"])
    if uploaded_file is not None:
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".atf", delete=False) as tmp:
            tmp.write(uploaded_file.getbuffer())
            bundle_path = tmp.name
        try:
            bundle = ATFBundleManager.load(bundle_path)
            st.sidebar.success("Upload concluído com sucesso!")
        except Exception as e:
            st.sidebar.error(f"Erro ao carregar: {str(e)}")

# If bundle is loaded, display layout
if bundle:
    metadata = bundle.metadata
    events = bundle.events
    
    # 1. Metric Cards
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.markdown(f"""
        <div class="metric-card">
            <small style="color:#8b949e">AGENT SOURCE</small>
            <h3>{html.escape(metadata.source.agent)} <span style="font-size:0.8rem;color:#8b949e">v{html.escape(metadata.source.agent_version or '0.1')}</span></h3>
            <small style="color:#1f6feb">{html.escape(metadata.source.model)}</small>
        </div>
        """, unsafe_allow_html=True)
    with col2:
        st.markdown(f"""
        <div class="metric-card">
            <small style="color:#8b949e">TOTAL EVENTS</small>
            <h3>{len(events)}</h3>
            <small style="color:#11a685">{sum(1 for e in events if e.type == "message")} Conversational turns</small>
        </div>
        """, unsafe_allow_html=True)
    with col3:
        # Pre-compute parents for O(N) fork detection
        parent_counts = {}
        for e in events:
            if e.parent_id:
                parent_counts[e.parent_id] = parent_counts.get(e.parent_id, 0) + 1
        
        # A fork node is a parent with more than 1 child
        forks_count = sum(1 for p, count in parent_counts.items() if count > 1)
        
        st.markdown(f"""
        <div class="metric-card">
            <small style="color:#8b949e">ACTIVE FORKS / BRANCHES</small>
            <h3>{forks_count}</h3>
            <small style="color:#e1b12c">Non-linear exploration points</small>
        </div>
        """, unsafe_allow_html=True)
    with col4:
        st.markdown(f"""
        <div class="metric-card">
            <small style="color:#8b949e">SNAPSHOTS PACKAGED</small>
            <h3>{len(metadata.workspace.snapshots)}</h3>
            <small style="color:#8b949e">VCS: {html.escape(metadata.workspace.vcs.type if metadata.workspace.vcs else 'None')}</small>
        </div>
        """, unsafe_allow_html=True)

    # 2. Main Tabs
    tab_chat, tab_graph, tab_snapshots, tab_metadata = st.tabs([
        "💬 Histórico da Sessão (Thread)",
        "📊 Grafo de Execução (DAG)",
        "📂 Snapshots do Workspace",
        "📋 Metadados Completos"
    ])
    
    with tab_chat:
        st.write("### Trilha do Histórico")
        
        # Filtering
        st.sidebar.markdown("---")
        st.sidebar.header("🔍 Filtros de Eventos")
        show_messages = st.sidebar.checkbox("Mensagens Chat", value=True)
        show_tool_calls = st.sidebar.checkbox("Tool Calls", value=True)
        show_tool_results = st.sidebar.checkbox("Tool Results", value=True)
        show_systems = st.sidebar.checkbox("Mensagens de Sistema", value=False)
        show_errors = st.sidebar.checkbox("Erros", value=True)

        filtered_events = []
        for e in events:
            if e.type == "message" and show_messages:
                filtered_events.append(e)
            elif e.type == "tool_call" and show_tool_calls:
                filtered_events.append(e)
            elif e.type == "tool_result" and show_tool_results:
                filtered_events.append(e)
            elif e.type == "system" and show_systems:
                filtered_events.append(e)
            elif e.type == "error" and show_errors:
                filtered_events.append(e)

        # Pagination
        page_size = st.sidebar.selectbox("Tamanho da Página", [10, 20, 50, 100, "Todos"])
        
        if not filtered_events:
            st.info("Nenhum evento corresponde aos filtros selecionados.")
        else:
            if page_size == "Todos":
                paginated_events = filtered_events
                total_pages = 1
                current_page = 1
            else:
                total_pages = (len(filtered_events) - 1) // page_size + 1
                current_page = st.sidebar.number_input("Página", min_value=1, max_value=total_pages, value=1)
                start_idx = (current_page - 1) * page_size
                end_idx = start_idx + page_size
                paginated_events = filtered_events[start_idx:end_idx]
                
            st.write(f"Exibindo eventos {start_idx+1 if page_size != 'Todos' else 1} a {min(start_idx+page_size, len(filtered_events)) if page_size != 'Todos' else len(filtered_events)} de {len(filtered_events)}")

            for event in paginated_events:
                # Fork indicators using cached O(1) checks
                is_fork = parent_counts.get(event.parent_id, 0) > 1 if event.parent_id else False
                if is_fork:
                    st.markdown(f"⛓️ **Nova Ramificação / Fork** (Parent: `{event.parent_id}`)")
                    
                if event.type == "message":
                    content_text = event.content[0].data if event.content else ""
                    # XSS prevention by escaping text before rendering
                    escaped_text = html.escape(content_text).replace('\n', '<br/>')
                    
                    if event.role == "user":
                        st.markdown(f"""
                        <div class="user-msg">
                            <strong>Usuário:</strong><br/>
                            {escaped_text}
                        </div>
                        """, unsafe_allow_html=True)
                    elif event.role == "assistant":
                        st.markdown(f"""
                        <div class="assistant-msg">
                            <strong>Assistente:</strong><br/>
                            {escaped_text}
                        </div>
                        """, unsafe_allow_html=True)
                        
                        if event.thinking:
                            with st.expander("💭 Raciocínio (Thinking Trace)", expanded=False):
                                st.write(event.thinking.content)
                
                elif event.type == "tool_call" and event.tool:
                    with st.container():
                        st.markdown(f"""
                        <div class="tool-box" style="border-left: 4px solid #e1b12c;">
                            ⚙️ <strong>Chamar Ferramenta:</strong> <code>{html.escape(event.tool.name)}</code> (ID: {html.escape(event.tool.call_id)})<br/>
                        </div>
                        """, unsafe_allow_html=True)
                        st.json(event.tool.arguments)
                        
                elif event.type == "tool_result" and event.tool:
                    with st.container():
                        st.markdown(f"""
                        <div class="tool-box" style="border-left: 4px solid #11a685;">
                            📥 <strong>Retorno de Ferramenta:</strong> <code>{html.escape(event.tool.name)}</code> (Status: {html.escape(event.tool.status or 'success')})<br/>
                        </div>
                        """, unsafe_allow_html=True)
                        raw_out = event.tool.output.raw if event.tool.output else ""
                        is_err = event.tool.output.is_error if event.tool.output else False
                        
                        if is_err:
                            st.error(raw_out)
                        else:
                            with st.expander("Ver retorno completo", expanded=False):
                                st.code(raw_out)
                
                elif event.type == "system":
                    content_text = event.content[0].data if event.content else ""
                    st.markdown(f"""
                    <div class="system-msg">
                        <strong>Sistema:</strong> {html.escape(content_text)}
                    </div>
                    """, unsafe_allow_html=True)
                    
                elif event.type == "error":
                    content_text = event.content[0].data if event.content else ""
                    st.error(f"Erro do Sistema: {html.escape(content_text)}")

    with tab_graph:
        st.write("### Árvore do Grafo de Conversa (DAG)")
        st.write("Representação visual das conexões de eventos. Mostra mensagens, chamadas de ferramentas e pontos de bifurcação (forks).")
        
        # Build Dot layout
        dot = ["digraph G {", '  bgcolor="#0e1117";', '  rankdir="TB";',
               '  node [color="#30363d", style=filled, fillcolor="#161b22", fontcolor="#c9d1d9", shape=box, fontname="Courier"];',
               '  edge [color="#8b949e", arrowhead=vee];']
        
        # Display maximum 60 nodes in the graph to avoid Streamlit web browser rendering bottleneck
        graph_events = events[:60]
        if len(events) > 60:
            st.warning(f"Sessão muito grande ({len(events)} eventos). Mostrando os primeiros 60 eventos no grafo.")
            
        for e in graph_events:
            color = "#30363d"
            fillcolor = "#161b22"
            label = e.type
            
            if e.type == "message":
                if e.role == "user":
                    color = "#1f6feb"
                    fillcolor = "#1f6feb22"
                    label = "User\\nMessage"
                else:
                    color = "#238636"
                    fillcolor = "#23863622"
                    label = "Assistant\\nMessage"
            elif e.type == "tool_call":
                color = "#e1b12c"
                fillcolor = "#e1b12c11"
                label = f"Tool Call\\n{e.tool.name if e.tool else ''}"
            elif e.type == "tool_result":
                color = "#11a685"
                fillcolor = "#11a68511"
                label = f"Tool Result\\n{e.tool.name if e.tool else ''}"
            elif e.type == "error":
                color = "#da3633"
                fillcolor = "#da363322"
                label = "Error"
                
            clean_label = label.replace('"', '\\"').replace('\n', '\\n')
            dot.append(f'  "{e.event_id}" [color="{color}", fillcolor="{fillcolor}", label="{clean_label}\\n({e.event_id})"];')
            
            if e.parent_id:
                # Only draw edge if parent is inside our visual nodes
                if any(x.event_id == e.parent_id for x in graph_events):
                    dot.append(f'  "{e.parent_id}" -> "{e.event_id}";')
                    
        dot.append("}")
        st.graphviz_chart("\n".join(dot))

    with tab_snapshots:
        st.write("### Arquivos Locais no Bundle")
        if metadata.workspace.snapshots:
            selected_snapshot = st.selectbox("Escolha o arquivo para inspecionar:", list(metadata.workspace.snapshots.keys()))
            if selected_snapshot:
                zip_path = metadata.workspace.snapshots[selected_snapshot]
                try:
                    content_bytes = ATFBundleManager.get_snapshot_content(bundle_path, zip_path)
                    content_str = content_bytes.decode('utf-8')
                    # Detect correct syntax highlighting extension
                    ext = Path(selected_snapshot).suffix.replace(".", "")
                    if ext == "yml":
                        ext = "yaml"
                    elif ext == "":
                        ext = "python"
                    st.code(content_str, language=ext)
                except Exception as e:
                    st.error(f"Erro ao ler snapshot: {str(e)}")
        else:
            st.info("Nenhum arquivo local foi snapshotado nesta sessão.")

    with tab_metadata:
        st.write("### Informações Completas do Envelope")
        st.json(metadata.model_dump())
