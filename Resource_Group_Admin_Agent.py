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
def azure_list_all_rg():
    """
    List all Azure Resource Groups
    """
    rgs = []
    for rg in resource_client.resource_groups.list():
        rgs.append({
            "name": rg.name,
            "location": rg.location,
            "tags": rg.tags
        })
    return pd.DataFrame(rgs)




@tool
def azure_validate_tags():
    """
    Find Resource Groups with missing tags
    """
    missing = []
    required_tags = ["Owner", "Environment", "CostCenter"]
 
    for rg in resource_client.resource_groups.list():
        tags = rg.tags or {}
        missing_tags = [t for t in required_tags if t not in tags]
        if missing_tags:
            missing.append({
                "resource_group": rg.name,
                "missing_tags": missing_tags
            })
    return pd.DataFrame(missing)




@tool
def azure_check_policy_compliance_rg(resource_group_name: str):
    """
    Check policy compliance for a Resource Group
    """
    results = policy_client.policy_states.list_query_results_for_resource_group(
        policy_states_resource="latest",
        subscription_id=SUBSCRIPTION_ID,
        resource_group_name=resource_group_name
    )


    data = []


    for r in results:
        data.append({
            "policy": r.policy_definition_name,
            "compliance": r.compliance_state,
            "resource": r.resource_id
        })


    return pd.DataFrame(data)




# @tool
# def azure_list_activity_log_rg(resource_group_name: str):
#     """
#     List activity logs for a Resource Group
#     """
#     logs = monitor_client.activity_logs.list(
#         filter=f"resourceGroupName eq '{resource_group_name}'"
#     )
 
#     data = [{
#         "operation": log.operation_name.localized_value,
#         "status": log.status.localized_value,
#         "caller": log.caller,
#         "event_time": log.event_timestamp
#     } for log in logs]
 
#     return pd.DataFrame(data)




@tool
def azure_list_activity_log_rg(resource_group_name: str):
    """
    List activity logs for a Resource Group (last 30 days)
    """


    # Azure Activity Logs support max last 90 days
    end_time = datetime.utcnow()
    start_time = end_time - timedelta(days=30)


    # Azure expects ISO 8601 format
    time_filter = (
        f"eventTimestamp ge '{start_time.isoformat()}Z' "
        f"and eventTimestamp le '{end_time.isoformat()}Z' "
        f"and resourceGroupName eq '{resource_group_name}'"
    )


    try:
        logs = monitor_client.activity_logs.list(filter=time_filter)


        data = []
        for log in logs:
            data.append({
                "operation": log.operation_name.localized_value if log.operation_name else None,
                "status": log.status.localized_value if log.status else None,
                "caller": log.caller,
                "event_time": str(log.event_timestamp)
            })


        if not data:
            return pd.DataFrame(
                [{"message": f"No activity logs found for RG '{resource_group_name}' in last 30 days"}]
            )


        return pd.DataFrame(data)


    except HttpResponseError as e:
        return pd.DataFrame(
            [{"error": "Failed to fetch activity logs", "details": str(e)}]
        )








# -- GRAPH --  
class State(TypedDict):
    messages: Annotated[list, add_messages]
 
tools = [
    azure_list_all_rg,
    azure_validate_tags,
    azure_check_policy_compliance_rg,
    azure_list_activity_log_rg
]


llm_with_tools = llm.bind_tools(tools)


def rg_admin_agent(state):
    return {
        "messages": [
            llm_with_tools.invoke(
                [SystemMessage("You are Azure Resource Group Admin Agent")] +
                state["messages"]
            )
        ]
    }






def rg_admin_subgraph(state: State) -> State:
    '''
    Sub-agent for alert management in azure
    This agent uses tools to fetch and analyze alerts .
    Args:
    state (State): The current state of the conversation.
    Returns:
    compiled alert admin graph.
    '''


    graph = StateGraph(State)


    graph.add_node("rg_admin_agent", rg_admin_agent)


    tool_node = ToolNode(tools=tools)
    graph.add_node("tools", tool_node)


    graph.add_conditional_edges(
        "rg_admin_agent",
        tools_condition,
    )


    graph.add_edge("tools", "rg_admin_agent")


    graph.set_entry_point("rg_admin_agent")
    graph.set_finish_point("rg_admin_agent")


    rg_admin_graph = graph.compile()
 
    print('',rg_admin_graph.get_graph().draw_ascii())
    return rg_admin_graph






# rg_admin_graph = rg_admin_subgraph(State)


# while True:
#    user_input = input('User: ')
#    if user_input.lower() in ['quit', 'exit', 'bye',  'q']:
#        print('Goodbye!')
#        break


#    for event in rg_admin_graph.stream({'messages': ('user', user_input)}):
#        for value in event.values():
#            print(f'Assistant: {value["messages"][-1].content}')
#            print('-' * 20)




















# @tool
# def azure_list_all_rg():
#     """
#     You are the Azure Resource Group Inventory Tool.


# Your task is to fetch all Resource Groups in the subscription and return:
# - resource group name
# - region / location
# - tags (if present)


# Rules:
# - Do not guess or fabricate resource names
# - If no resource groups are found, return an empty list
# - Do not summarize — return exact values


# Output Format:
# {
#   "tool_name": "azure_list_all_rg",
#   "status": "success",
#   "summary": "<count> resource groups found",
#   "data": [
#     {
#       "name": "<rg-name>",
#       "location": "<region>",
#       "tags": { ... }
#     }
#   ]
# }
#     """
#     return [
#         {"name": "rg-admin-agent", "location": "eastus", "tags": {"Owner": "Cloud"}},
#         {"name": "rg-data-prod", "location": "centralus", "tags": {"Env": "Prod"}},
#         {"name": "rg-app-dev", "location": "westus", "tags": {}}
#     ]
# output = azure_list_all_rg()
# print(output)








 






 

