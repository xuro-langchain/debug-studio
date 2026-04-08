from langgraph.graph import StateGraph
from typing import TypedDict


class State(TypedDict):
    messages: list


def node(state: State) -> State:
    return {"messages": state["messages"]}


builder = StateGraph(State)
builder.add_node("node", node)
builder.set_entry_point("node")
builder.set_finish_point("node")
graph = builder.compile()
