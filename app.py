"""Streamlit UI for the PostgreSQL self-healing Text-to-SQL agent."""

import pandas as pd
import streamlit as st

from agent_workflow import TextToSQLAgent
from db import get_connection, list_databases


st.set_page_config(page_title="Self-Healing Text-to-SQL", page_icon="🤖", layout="wide")
st.title("🤖 Self-Healing PostgreSQL Text-to-SQL")
st.caption("Ask questions in plain English. The agent inspects your schema, validates SQL, and repairs PostgreSQL errors up to two times.")


if "agent" not in st.session_state:
    st.session_state.agent = None
if "agent_database" not in st.session_state:
    st.session_state.agent_database = None
if "messages" not in st.session_state:
    st.session_state.messages = []


@st.cache_data(ttl=300)
def available_databases():
    connection = get_connection()
    cursor = connection.cursor()
    try:
        return list_databases(cursor)
    finally:
        cursor.close()
        connection.close()


def close_current_agent():
    if st.session_state.agent is not None:
        try:
            st.session_state.agent.close()
        except Exception:
            pass
        st.session_state.agent = None


with st.sidebar:
    st.header("Connection")
    try:
        databases = available_databases()
    except Exception as exc:
        databases = []
        st.error(f"Could not discover PostgreSQL databases: {exc}")

    choices = ["— Choose a database —"] + databases
    selected = st.selectbox("Database", choices)
    if selected != "— Choose a database —" and selected != st.session_state.agent_database:
        close_current_agent()
        try:
            st.session_state.agent = TextToSQLAgent(
                get_connection(selected), database_name=selected, max_retries=2
            )
            st.session_state.agent_database = selected
            st.session_state.messages = []
            st.success(f"Connected to {selected}")
        except Exception as exc:
            st.session_state.agent_database = None
            st.error(f"Could not initialize the agent: {exc}")

    st.divider()
    st.markdown("**Safety controls**")
    st.write("• PostgreSQL only")
    st.write("• Single read-only SELECT")
    st.write("• Two repair retries maximum")
    st.write("• Structured Pydantic response")


for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        if message["role"] == "user":
            st.write(message["text"])
            continue
        response = message["response"]
        if response["status"] == "success":
            st.success(f"Completed in {response['attempts']} attempt(s).")
            st.code(response["sql"], language="sql")
            if response.get("explanation"):
                st.write(response["explanation"])
            if response["rows"]:
                st.dataframe(pd.DataFrame(response["rows"]), use_container_width=True)
            else:
                st.info("The query succeeded but returned no rows.")
        else:
            st.error(response.get("error") or "The agent could not answer the question.")
        if response.get("repair_history"):
            with st.expander(f"Repair history ({response['retries']} retry/ies)"):
                for item in response["repair_history"]:
                    st.markdown(f"**Attempt {item['attempt']} error**")
                    st.code(item["error"], language="text")
                    if item.get("failed_sql"):
                        st.code(item["failed_sql"], language="sql")


if st.session_state.agent is None:
    st.info("Choose a PostgreSQL database in the sidebar to begin.")
elif prompt := st.chat_input("Ask a question about your data..."):
    st.session_state.messages.append({"role": "user", "text": prompt})
    with st.chat_message("user"):
        st.write(prompt)
    with st.chat_message("assistant"):
        with st.spinner("Inspecting schema and thinking..."):
            response = st.session_state.agent.run(prompt)
        payload = response.model_dump(mode="json")
        st.session_state.messages.append({"role": "assistant", "response": payload})
        st.rerun()

