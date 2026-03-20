import pandas as pd
import json
from dotenv import load_dotenv
from langchain_core.messages import SystemMessage
from langgraph.prebuilt import ToolNode, tools_condition
from langchain.tools import tool
from langgraph.graph import StateGraph
from typing import Annotated
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages
from azure.identity import DefaultAzureCredential
from azure.identity import InteractiveBrowserCredential
from azure.mgmt.resource import ResourceManagementClient
from azure.mgmt.monitor import MonitorManagementClient
from azure.mgmt.policyinsights import PolicyInsightsClient
from azure.mgmt.authorization import AuthorizationManagementClient
from langgraph.prebuilt import ToolNode
from langgraph.prebuilt import tools_condition
from langchain_core.messages import AnyMessage
from langgraph.graph import StateGraph, START, END
import mlflow
from langchain_openai import AzureChatOpenAI
from datetime import datetime, timedelta
from azure.core.exceptions import HttpResponseError
import os
import requests
 
load_dotenv()
 
SUBSCRIPTION_ID = os.getenv("AZURE_SUBSCRIPTION_ID")
RG_SCOPE = os.getenv("AZURE_RG_SCOPE")
credentials = DefaultAzureCredential()
 
resource_client = ResourceManagementClient(credentials, SUBSCRIPTION_ID)
monitor_client = MonitorManagementClient(credentials, SUBSCRIPTION_ID)
policy_client = PolicyInsightsClient(credentials, SUBSCRIPTION_ID)






model_name ="gpt-4o-mini"
deployment ="gpt-4o-mini"
 
subscription_key =""
 
llm = AzureChatOpenAI(
    api_key=subscription_key,
    azure_endpoint="https://aif-admin-agent.openai.azure.com/",
    api_version="2024-12-01-preview",
    deployment_name="gpt-4o-mini",
    temperature=0
)




@tool
def azure_validate_std_catalog_tags():
    """
    Validate resource groups against standard tag catalog and allowed values
    """


    # Standard tag catalog (can be externalized later)
    standard_catalog = {
        "Owner": ["IT", "Finance", "HR"],
        "Environment": ["Dev", "Test", "Prod"],
        "CostCenter": ["1001", "1002", "1003"]
    }


    violations = []


    for rg in resource_client.resource_groups.list():
        tags = rg.tags or {}


        for tag, allowed_values in standard_catalog.items():
            if tag not in tags:
                violations.append({
                    "resource_group": rg.name,
                    "tag": tag,
                    "issue": "Missing tag"
                })
            elif tags[tag] not in allowed_values:
                violations.append({
                    "resource_group": rg.name,
                    "tag": tag,
                    "issue": f"Invalid value '{tags[tag]}'"
                })


    if not violations:
        return pd.DataFrame(
            [{"message": "All resource groups comply with standard tag catalog"}]
        )


    return pd.DataFrame(violations)






@tool
def azure_report_untagged_incorrect_taggged_resource():
    """
    Report untagged or incorrectly tagged resource groups
    """


    required_tags = ["Owner", "Environment", "CostCenter"]
    findings = []


    for rg in resource_client.resource_groups.list():
        tags = rg.tags or {}


        for tag in required_tags:
            if tag not in tags or not tags[tag]:
                findings.append({
                    "resource_group": rg.name,
                    "tag": tag,
                    "issue": "Missing or empty tag"
                })


    if not findings:
        return pd.DataFrame(
            [{"message": "No untagged or incorrectly tagged resource groups found"}]
        )


    return pd.DataFrame(findings)






@tool
def azure_exceptions_audit():
    """
    Audit tagging exceptions based on exemption tags
    """


    exceptions = []


    for rg in resource_client.resource_groups.list():
        tags = rg.tags or {}


        if tags.get("TaggingException", "").lower() == "true":
            exceptions.append({
                "resource_group": rg.name,
                "exception_reason": tags.get("ExceptionReason", "Not provided")
            })


    if not exceptions:
        return pd.DataFrame(
            [{"message": "No tagging exceptions found"}]
        )


    return pd.DataFrame(exceptions)






class State(TypedDict):
    messages: Annotated[list, add_messages]


tools = [azure_validate_std_catalog_tags,
         azure_report_untagged_incorrect_taggged_resource,
         azure_exceptions_audit]


llm_with_tools = llm.bind_tools(tools)




def tagging_agent(state):
    return {
        "messages": [
            llm_with_tools.invoke(
                [SystemMessage(
                    "You are Azure Tagging and Standards governance agent. "
                    "your responsibilty is to audit tagging compliance, "
                    "report missing or invalid tags, and identify approved exceptions."
                    "do nt modify tags. return structured governance output."
                )] + state["messages"]
            )
        ]
    }






def tagging_agent_subgraph(state: State) -> State:
    '''
    Sub-agent for alert management in azure
    This agent uses tools to fetch and analyze alerts .
    Args:
    state (State): The current state of the conversation.
    Returns:
    compiled alert admin graph.
    '''
    graph = StateGraph(State)


    graph.add_node("tagging_agent", tagging_agent)


    tool_node = ToolNode(tools=tools)


    graph.add_node("tools", tool_node)


    graph.add_conditional_edges(
        "tagging_agent",
        tools_condition,
        )
   
    graph.add_edge("tools", "tagging_agent")


    graph.set_entry_point("tagging_agent")
    graph.set_finish_point("tagging_agent")


    tagging_graph = graph.compile()


    print(tagging_graph.get_graph().draw_ascii())
    return tagging_graph




rbac_policy_agent = tagging_agent_subgraph(State)


while True:
   user_input = input('User: ')
   if user_input.lower() in ['quit', 'exit', 'bye',  'q']:
       print('Goodbye!')
       break


   for event in rbac_policy_agent.stream({'messages': ('user', user_input)}):
       for value in event.values():
           print(f'Assistant: {value["messages"][-1].content}')
           print('-' * 20)

