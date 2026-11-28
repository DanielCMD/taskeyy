"""
Dashboard component for Taskeyy.
"""
import streamlit as st
import plotly.express as px
import pandas as pd
from taskeyy.database import TaskDatabase

# Fuso oficial do projeto. Todas as datas chegam do banco em UTC
# (TIMESTAMPTZ) e sao convertidas para ca antes de qualquer exibicao
# ou agrupamento.
BRT = "America/Sao_Paulo"


def _load_dataframe(db: TaskDatabase) -> pd.DataFrame | None:
    """
    Carrega todas as tarefas em um DataFrame com as datas normalizadas.

    Args:
        db: conexao com o banco.

    Returns:
        DataFrame com as datas em America/Sao_Paulo, ou None se
        nao houver tarefas.
    """
    tasks = db.get_all_tasks()

    if not tasks:
        return None

    df = pd.DataFrame(tasks)

    # Timestamps vindos do banco: UTC -> Sao Paulo
    for column in ("date_created", "date_real"):
        if column in df.columns:
            df[column] = (
                pd.to_datetime(df[column], errors="coerce", utc=True)
                .dt.tz_convert(BRT)
            )

    # Datas puras (sem hora): nao passam por conversao de fuso
    for column in ("date_start", "date_planned"):
        if column in df.columns:
            df[column] = pd.to_datetime(df[column], errors="coerce")

    if "assignee" not in df.columns:
        df["assignee"] = None

    return df


def render_activity_report(df: pd.DataFrame) -> None:
    """
    Relatorio de atividades: o que foi concluido, por quem, em qual
    projeto e em que semana.

    Esta e a secao que responde "o que a equipe fez no periodo".
    """

    st.subheader("🗓️ Atividades Concluídas")

    done = df[df["status"] == "Feito"].dropna(subset=["date_real"]).copy()

    if done.empty:
        st.info("Nenhuma tarefa concluída registrada ainda.")
        return

    # Inicio da semana (segunda-feira). Remove o fuso antes de calcular:
    # o pandas nao converte datas com fuso direto para periodo.
    local = done["date_real"].dt.tz_localize(None)
    done["semana"] = (local - pd.to_timedelta(local.dt.weekday, unit="D")).dt.normalize()
    done["responsavel"] = done["assignee"].fillna("Não atribuído")

    col_periodo, col_projeto = st.columns([1, 2])

    with col_periodo:
        semanas = st.selectbox(
            "Período",
            options=[4, 8, 12, 26],
            index=1,
            format_func=lambda x: f"Últimas {x} semanas",
            key="activity_weeks",
        )

    with col_projeto:
        projetos = sorted(done["list_name"].dropna().unique())
        selecionados = st.multiselect(
            "Projetos",
            options=projetos,
            default=projetos,
            key="activity_lists",
        )

    corte = pd.Timestamp.now(tz=BRT).normalize() - pd.Timedelta(weeks=semanas)
    recorte = done[(done["date_real"] >= corte) & (done["list_name"].isin(selecionados))]

    col_total, col_pessoas, col_projetos = st.columns(3)
    col_total.metric("Concluídas no período", len(recorte))
    col_pessoas.metric("Responsáveis", recorte["responsavel"].nunique())
    col_projetos.metric("Projetos", recorte["list_name"].nunique())

    if recorte.empty:
        st.warning("Nenhuma tarefa concluída no período e filtros selecionados.")
        return

    # --- Grafico: concluidas por semana, empilhadas por projeto ---
    por_semana = (
        recorte.groupby(["semana", "list_name"])
        .size()
        .reset_index(name="Quantidade")
        .sort_values("semana")
    )

    # Rotulo curto por semana; eixo como categoria para nao
    # desenhar marcas intermediarias de dias.
    por_semana["semana_label"] = por_semana["semana"].dt.strftime("%d/%m")

    figura = px.bar(
        por_semana,
        x="semana_label",
        y="Quantidade",
        color="list_name",
        labels={
            "semana_label": "Semana de",
            "Quantidade": "Tarefas",
            "list_name": "Projeto",
        },
        title="Concluídas por semana",
    )
    figura.update_xaxes(type="category")
    st.plotly_chart(figura, use_container_width=True)

    # --- Tabela: responsavel x projeto ---
    st.markdown("**Concluídas por responsável e projeto**")

    resumo = (
        recorte.groupby(["responsavel", "list_name"])
        .size()
        .reset_index(name="Concluídas")
        .sort_values("Concluídas", ascending=False)
        .rename(columns={"responsavel": "Responsável", "list_name": "Projeto"})
    )
    st.dataframe(resumo, use_container_width=True, hide_index=True)

    # --- Tabela detalhada ---
    st.markdown("**Detalhe das tarefas concluídas**")

    detalhe = recorte[
        ["date_real", "list_name", "title", "responsavel", "priority", "origin"]
    ].copy()

    # Ordena pelo datetime, antes de formatar: string dd/mm/aaaa nao ordena.
    detalhe = detalhe.sort_values("date_real", ascending=False)

    # Tarefas antigas foram gravadas em coluna DATE: o horario nunca
    # existiu. Quando vier meia-noite, exibimos so a data para nao
    # sugerir uma precisao que o dado nao tem.
    sem_hora = (detalhe["date_real"].dt.hour == 0) & (
        detalhe["date_real"].dt.minute == 0
    )
    formatado = detalhe["date_real"].dt.strftime("%d/%m/%Y %H:%M")
    formatado = formatado.where(
        ~sem_hora, detalhe["date_real"].dt.strftime("%d/%m/%Y")
    )
    detalhe["date_real"] = formatado

    st.dataframe(
        detalhe,
        use_container_width=True,
        hide_index=True,
        column_config={
            "date_real": "Concluída em",
            "list_name": "Projeto",
            "title": "Título",
            "responsavel": "Responsável",
            "priority": "Prioridade",
            "origin": "Origem",
        },
    )


def render_dashboard(db: TaskDatabase) -> None:
    """
    Render the strategic dashboard for management.
    """

    st.title("📊 Dashboard Estratégico")
    st.markdown("Visão geral do andamento dos projetos e tarefas.")

    df = _load_dataframe(db)

    if df is None:
        st.info("Nenhuma tarefa no sistema ainda.")
        return

    # --- MÉTRICAS GERAIS ---
    st.subheader("Resumo Geral")
    col1, col2, col3, col4 = st.columns(4)

    total = len(df)
    done = len(df[df["status"] == "Feito"])
    pending = total - done
    critical = len(df[(df["priority"] == "Crítico") & (df["status"] != "Feito")])

    col1.metric("Total de Tarefas", total)
    col2.metric("Concluídas", done)
    col3.metric("Pendentes", pending)
    col4.metric("Críticas Abertas", critical, delta_color="inverse")

    st.divider()

    # --- GRÁFICOS ---
    col_chart1, col_chart2 = st.columns(2)

    with col_chart1:
        st.markdown("**Tarefas por Status**")
        status_counts = df["status"].value_counts().reset_index()
        status_counts.columns = ["Status", "Quantidade"]

        fig_status = px.pie(
            status_counts,
            names="Status",
            values="Quantidade",
            color="Status",
            color_discrete_map={
                "Backlog": "#9E9E9E",
                "Fazendo": "#2196F3",
                "Bloqueio": "#F44336",
                "Feito": "#4CAF50",
            },
            hole=0.4,
        )
        st.plotly_chart(fig_status, use_container_width=True)

    with col_chart2:
        st.markdown("**Criadas vs. Concluídas (Últimos 30 dias)**")

        hoje = pd.Timestamp.now(tz=BRT)
        trinta_dias_atras = hoje - pd.Timedelta(days=30)

        df_created = df[df["date_created"] >= trinta_dias_atras].copy()
        df_created["date_only"] = df_created["date_created"].dt.date
        created_counts = (
            df_created.groupby("date_only").size().reset_index(name="Quantidade")
        )
        created_counts["Tipo"] = "Criadas"

        df_done = df[df["date_real"] >= trinta_dias_atras].copy()

        if not df_done.empty:
            df_done["date_only"] = df_done["date_real"].dt.date
            done_counts = (
                df_done.groupby("date_only").size().reset_index(name="Quantidade")
            )
            done_counts["Tipo"] = "Concluídas"
            combined = pd.concat([created_counts, done_counts])
        else:
            combined = created_counts

        if not combined.empty:
            fig_daily = px.bar(
                combined,
                x="date_only",
                y="Quantidade",
                color="Tipo",
                barmode="group",
                labels={
                    "date_only": "Data",
                    "Quantidade": "Tarefas",
                    "Tipo": "Legenda",
                },
                color_discrete_map={
                    "Criadas": "#005B70",
                    "Concluídas": "#F58220",
                },
            )
            fig_daily.update_xaxes(tickformat="%d/%m")
            st.plotly_chart(fig_daily, use_container_width=True)
        else:
            st.info("Nenhuma atividade nos últimos 30 dias.")

    st.divider()

    # --- RELATORIO DE ATIVIDADES ---
    render_activity_report(df)

    st.divider()

    # --- TABELA DE TAREFAS CRÍTICAS ---
    st.subheader("⚠️ Tarefas Críticas Abertas")
    critical_tasks = df[
        (df["priority"].isin(["Crítico", "Alta"])) & (df["status"] != "Feito")
    ]

    if not critical_tasks.empty:
        tabela = critical_tasks[
            ["list_name", "title", "status", "priority", "assignee", "date_planned"]
        ].copy()
        tabela["date_planned"] = tabela["date_planned"].dt.strftime("%d/%m/%Y")

        st.dataframe(
            tabela,
            use_container_width=True,
            hide_index=True,
            column_config={
                "list_name": "Projeto",
                "title": "Título",
                "status": "Status",
                "priority": "Prioridade",
                "assignee": "Responsável",
                "date_planned": "Planejado",
            },
        )
    else:
        st.success("Nenhuma tarefa crítica pendente. Excelente!")
