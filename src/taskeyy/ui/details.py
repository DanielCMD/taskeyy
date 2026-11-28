"""
Details panel component for Taskeyy.
"""
from zoneinfo import ZoneInfo

import streamlit as st
from taskeyy.database import TaskDatabase

BRT = ZoneInfo("America/Sao_Paulo")


def _format_datetime(value, fmt: str = "%d/%m/%Y %H:%M") -> str:
    """
    Formata um datetime vindo do banco (UTC) no fuso de Sao Paulo.

    Quando o horario for exatamente meia-noite, exibe so a data:
    as tarefas antigas foram gravadas em coluna DATE e nao tinham hora.
    """
    if not value:
        return "N/A"
    if getattr(value, "tzinfo", None) is not None:
        value = value.astimezone(BRT)
    if "%H" in fmt and (value.hour, value.minute) == (0, 0):
        fmt = "%d/%m/%Y"
    return value.strftime(fmt)


def render_details_panel(db: TaskDatabase) -> None:
    """
    Render the right panel with the details of the selected task.
    """
    task_id = st.session_state.get("selected_task_id")
    if not task_id:
        st.info("👈 Selecione uma tarefa no centro.")
        return

    list_id = st.session_state.get("selected_list_id")
    tasks = db.get_tasks_by_list(list_id)
    task = next((t for t in tasks if t["id"] == task_id), None)
    
    if not task:
        st.error("Tarefa não encontrada.")
        return

    st.subheader("🔍 Detalhes")
    
    edit_key = f"edit_mode_{task_id}"
    if edit_key not in st.session_state:
        st.session_state[edit_key] = False

    # --- MODO DE EDIÇÃO ---
    if st.session_state[edit_key]:
        st.markdown(f"### ✏️ Editando")
        with st.form(key=f"form_edit_{task_id}"):
            edit_title = st.text_input("Título", value=task['title'])
            edit_desc = st.text_area("Descrição", value=task['description'] or "")
            
            col_e1, col_e2 = st.columns(2)
            with col_e1:
                edit_priority = st.selectbox("Prioridade", ["Baixa", "Média", "Alta", "Crítico"], index=["Baixa", "Média", "Alta", "Crítico"].index(task['priority']))
                edit_origin = st.text_input("Origem", value=task['origin'] or "")
            with col_e2:
                edit_assignee = st.text_input("Responsável", value=task.get('assignee') or "")
                edit_date = st.date_input("Data Planejada", value=task['date_planned'] if task['date_planned'] else None)
            
            col_btn1, col_btn2 = st.columns(2)
            with col_btn1:
                if st.form_submit_button("Salvar", type="primary", use_container_width=True):
                    date_str = edit_date.strftime("%Y-%m-%d") if edit_date else None
                    db.update_task_details(
                        task_id,
                        edit_title,
                        edit_desc,
                        edit_priority,
                        task['status'],
                        edit_origin,
                        date_str,
                        edit_assignee,
                    )
                    st.session_state[edit_key] = False
                    st.toast("Tarefa atualizada!", icon="✅")
                    st.rerun()
            with col_btn2:
                if st.form_submit_button("Cancelar", use_container_width=True):
                    st.session_state[edit_key] = False
                    st.rerun()
        
    # --- MODO DE VISUALIZAÇÃO ---
    else:
        col_title, col_btn = st.columns([3, 1])
        with col_title:
            st.markdown(f"### {task['title']}")
        with col_btn:
            if st.button("✏️ Editar", use_container_width=True):
                st.session_state[edit_key] = True
                st.rerun()

        st.markdown(f"**Status:** {task['status']} | **Prioridade:** {task['priority']}")
        st.markdown(f"**Responsável:** {task.get('assignee') or 'Não atribuído'}")
        
        if task['description']:
            st.markdown("**Descrição:**")
            st.info(task['description'])
            
        col1, col2 = st.columns(2)
        with col1:
            st.caption(f"**Criado em:** {_format_datetime(task['date_created'], '%d/%m/%Y %H:%M')}")
            st.caption(f"**Planejado:** {_format_datetime(task['date_planned'], '%d/%m/%Y')}")
            st.caption(f"**Concluído em:** {_format_datetime(task['date_real'])}")
        with col2:
            st.caption(f"**Origem:** {task['origin'] or 'N/A'}")
            
        st.divider()
        
        st.markdown("**Atualizar Status:**")
        new_status = st.radio(
            "Mudar para:", 
            ["Backlog", "Fazendo", "Bloqueio", "Feito"], 
            index=["Backlog", "Fazendo", "Bloqueio", "Feito"].index(task['status']),
            horizontal=True,
            key=f"status_radio_{task_id}"
        )
        if new_status != task['status']:
            if st.button("Salvar Novo Status", key=f"btn_status_{task_id}"):
                db.update_task_status(task_id, new_status)
                st.rerun()

        st.markdown("**Zona de Perigo:**")
        if st.button("🗑️ Deletar Tarefa", type="secondary", use_container_width=True):
            db.delete_task(task_id)
            st.session_state["selected_task_id"] = None
            st.toast("Tarefa deletada.", icon="🗑️")
            st.rerun()

    st.divider()

    # Comments
    st.markdown("**Comentários:**")
    comments = db.get_comments_by_task(task_id)
    for c in comments:
        st.markdown(f"- {c['content']} *(em {_format_datetime(c['created_at'])})*")
        
    new_comment = st.text_area("Novo comentário", key=f"comment_{task_id}")
    if st.button("Adicionar Comentário", key=f"btn_comment_{task_id}"):
        if new_comment.strip():
            db.create_comment(task_id, new_comment)
            if f"comment_{task_id}" in st.session_state:
                del st.session_state[f"comment_{task_id}"]
            st.rerun()
