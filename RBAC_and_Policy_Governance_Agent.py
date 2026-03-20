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
from azure.mgmt.resource import PolicyClient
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
auth_client = AuthorizationManagementClient(credentials, SUBSCRIPTION_ID)
policy_assignment_client = PolicyClient(credentials, SUBSCRIPTION_ID)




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
def azure_ennumerate_role_definitions():
    """
    Enumerate RBAC Role Definitions in the subscription
    """
    roles = []


    for role in auth_client.role_definitions.list(
        scope=f"/subscriptions/{SUBSCRIPTION_ID}"
    ):
        roles.append({
            "role_name": role.role_name,
            "role_id": role.id,
            "description": role.description
        })


    return pd.DataFrame(roles)






# @tool
# def azure_list_assignments_by_scope(scope: str):
#     """
#     List RBAC role assignments for a given Azure scope.
#     Accepts subscription ID, full ARM scope, or resource group name.
#     """


#     # Normalize scope safely
#     normalized_scope = scope.strip()


#     # Case 1: User passed only subscription ID
#     if normalized_scope.count("-") == 4 and not normalized_scope.startswith("/subscriptions/"):
#         normalized_scope = f"/subscriptions/{normalized_scope}"


#     # Case 2: User passed only RG name
#     if normalized_scope.startswith("rg-") and "/subscriptions/" not in normalized_scope:
#         normalized_scope = f"/subscriptions/{SUBSCRIPTION_ID}/resourceGroups/{normalized_scope}"


#     try:
#         results = []


#         for a in auth_client.role_assignments.list_for_scope(normalized_scope):
#             results.append({
#                 "principal_id": a.principal_id,
#                 "role_definition_id": a.role_definition_id,
#                 "scope": a.scope
#             })


#         if not results:
#             return pd.DataFrame(
#                 [{"message": f"No role assignments found for scope: {normalized_scope}"}]
#             )


#         return pd.DataFrame(results)


#     except HttpResponseError as e:
#         return pd.DataFrame(
#             [{
#                 "error": "Failed to fetch RBAC assignments",
#                 "input_scope": scope,
#                 "normalized_scope": normalized_scope,
#                 "details": str(e)
#             }]
#         )








@tool
def azure_list_assignments_by_scope(scope: str):
    """
    List RBAC role assignments for a given Azure scope.
    Accepts subscription ID, full ARM scope, or resource group name.
    """


    # Normalize scope safely
    normalized_scope = scope.strip()


    # Case 1: User passed only subscription ID
    if normalized_scope.count("-") == 4 and not normalized_scope.startswith("/subscriptions/"):
        normalized_scope = f"/subscriptions/{normalized_scope}"


    # Case 2: User passed only RG name
    if normalized_scope.startswith("rg-") and "/subscriptions/" not in normalized_scope:
        normalized_scope = f"/subscriptions/{SUBSCRIPTION_ID}/resourceGroups/{normalized_scope}"


        results = []


        for a in auth_client.role_assignments.list_for_scope(normalized_scope):
            results.append({
                "principal_id": a.principal_id,
                "role_definition_id": a.role_definition_id,
                "scope": a.scope
            })


        if not results:
            return pd.DataFrame(
                [{"message": f"No role assignments found for scope: {normalized_scope}"}]
            )


        return pd.DataFrame(results)










# @tool
# def azure_detect_over_permissioned_principals():
#     """
#     Detect principals assigned high-risk RBAC roles at subscription scope
#     (Owner / Contributor / User Access Administrator)
#     """


#     risky = []


#     # Always evaluate at subscription scope
#     subscription_scope = f"/subscriptions/{SUBSCRIPTION_ID}"


#     try:
#         for a in auth_client.role_assignments.list_for_scope(subscription_scope):
#             role_id = a.role_definition_id.lower()


#             if (
#                 "owner" in role_id
#                 or "contributor" in role_id
#                 or "useraccessadministrator" in role_id
#             ):
#                 risky.append({
#                     "principal_id": a.principal_id,
#                     "scope": a.scope,
#                     "role_definition_id": a.role_definition_id,
#                     "risk_level": "High"
#                 })


#         if not risky:
#             return pd.DataFrame(
#                 [{"message": "No over-permissioned principals detected"}]
#             )


#         return pd.DataFrame(risky)


#     except HttpResponseError as e:
#         return pd.DataFrame(
#             [{
#                 "error": "Failed to detect over-permissioned principals",
#                 "details": str(e)
#             }]
#         )






@tool
def azure_detect_over_permissioned_principals():
    """
    Detect principals assigned high-risk RBAC roles at subscription scope
    (Owner / Contributor / User Access Administrator)
    """


    risky = []


    # Always evaluate at subscription scope
    subscription_scope = f"/subscriptions/{SUBSCRIPTION_ID}"


    for a in auth_client.role_assignments.list_for_scope(subscription_scope):
            role_id = a.role_definition_id.lower()


            if (
                "owner" in role_id
                or "contributor" in role_id
                or "useraccessadministrator" in role_id
            ):
                risky.append({
                    "principal_id": a.principal_id,
                    "scope": a.scope,
                    "role_definition_id": a.role_definition_id,
                    "risk_level": "High"
                })




            if not risky:
                return pd.DataFrame(
                [{"message": "No over-permissioned principals detected"}]
            )


            return pd.DataFrame(risky)










# @tool
# def azure_validate_least_privilege_patterns():
#     """
#     Validate least-privilege patterns and detect RBAC violations
#     """


#     violations = []


#     # Always evaluate at subscription scope
#     subscription_scope = f"/subscriptions/{SUBSCRIPTION_ID}"


#     try:
#         for a in auth_client.role_assignments.list_for_scope(subscription_scope):
#             scope = a.scope.lower()
#             role_id = a.role_definition_id.lower()


#             # Rule 1: High-privilege roles at subscription scope
#             if (
#                 scope == subscription_scope.lower()
#                 and (
#                     "owner" in role_id
#                     or "contributor" in role_id
#                     or "useraccessadministrator" in role_id
#                 )
#             ):
#                 violations.append({
#                     "principal_id": a.principal_id,
#                     "scope": a.scope,
#                     "role_definition_id": a.role_definition_id,
#                     "issue": "High-privilege role assigned at subscription scope"
#                 })


#             # Rule 2: Assignments broader than resource group
#             elif scope == subscription_scope.lower():
#                 violations.append({
#                     "principal_id": a.principal_id,
#                     "scope": a.scope,
#                     "role_definition_id": a.role_definition_id,
#                     "issue": "Over-broad RBAC assignment — violates least privilege"
#                 })


#         if not violations:
#             return pd.DataFrame(
#                 [{"message": "No least-privilege violations detected"}]
#             )


#         return pd.DataFrame(violations)


#     except HttpResponseError as e:
#         return pd.DataFrame(
#             [{
#                 "error": "Failed to validate least privilege patterns",
#                 "details": str(e)
#             }]
#         )






@tool
def azure_validate_least_privilege_patterns():
    """
    Validate least-privilege patterns and detect RBAC violations
    """


    violations = []


    # Always evaluate at subscription scope
    subscription_scope = f"/subscriptions/{SUBSCRIPTION_ID}"


    for a in auth_client.role_assignments.list_for_scope(subscription_scope):
            scope = a.scope.lower()
            role_id = a.role_definition_id.lower()


            # Rule 1: High-privilege roles at subscription scope
            if (
                scope == subscription_scope.lower()
                and (
                    "owner" in role_id
                    or "contributor" in role_id
                    or "useraccessadministrator" in role_id
                )
            ):
                violations.append({
                    "principal_id": a.principal_id,
                    "scope": a.scope,
                    "role_definition_id": a.role_definition_id,
                    "issue": "High-privilege role assigned at subscription scope"
                })


            # Rule 2: Assignments broader than resource group
            elif scope == subscription_scope.lower():
                violations.append({
                    "principal_id": a.principal_id,
                    "scope": a.scope,
                    "role_definition_id": a.role_definition_id,
                    "issue": "Over-broad RBAC assignment — violates least privilege"
                })


    if not violations:
            return pd.DataFrame(
                [{"message": "No least-privilege violations detected"}]
            )


    return pd.DataFrame(violations)










@tool
def azure_policy_assignments_complaince():
    """
    Get subscription-level Azure Policy compliance summary
    """
    results = policy_client.policy_states.list_query_results_for_subscription(
        policy_states_resource="latest",
        subscription_id=SUBSCRIPTION_ID
    )


    data = []


    for r in results:
        data.append({
            "policy_name": r.policy_definition_name,
            "state": r.compliance_state,
            "resource": r.resource_id
        })


    return pd.DataFrame(data)








# @tool
# def azure_blueprint_assignments():
#     """
#     Retrieve Azure Blueprint assignments mapped from policy assignments
#     """
#     blueprints = []


#     assignments = policy_assignment_client.policy_assignments.list()


#     for a in assignments:
#         if a.identity and a.identity.type:
#             if "blueprint" in str(a.identity.type).lower():
#                 blueprints.append({
#                     "name": a.name,
#                     "scope": a.scope,
#                     "display_name": a.display_name
#                 })


#     return pd.DataFrame(blueprints)






@tool
def azure_blueprint_assignments():
    """
    Retrieve Azure Blueprint-related policy assignments
    (identified via naming conventions)
    """


    blueprints = []
    assignments = policy_assignment_client.policy_assignments.list()


    for a in assignments:
            name = (a.name or "").lower()
            display_name = (a.display_name or "").lower()
            policy_def_id = (a.policy_definition_id or "").lower()


            # Blueprint detection logic
            if (
                "blueprint" in name
                or "blueprint" in display_name
                or "/blueprints/" in policy_def_id
                or name.startswith("bp-")
            ):
                blueprints.append({
                    "policy_name": a.display_name or a.name,
                    "assignment_name": a.name,
                    "scope": a.scope
                })


    if not blueprints:
            return pd.DataFrame(
                [{"message": "No blueprint-related policy assignments found"}]
            )


    return pd.DataFrame(blueprints)










@tool
def azure_deny_effect_analysis():
    """
    Detect policies enforcing Deny effect and impacted resources
    """
    deny_results = []


    results = policy_client.policy_states.list_query_results_for_subscription(
        policy_states_resource="latest",
        subscription_id=SUBSCRIPTION_ID
    )


    for r in results:
        if r.policy_definition_action == "Deny":
            deny_results.append({
                "policy": r.policy_definition_name,
                "resource": r.resource_id,
                "timestamp": r.timestamp
            })


    return pd.DataFrame(deny_results)






class State(TypedDict):
    messages: Annotated[list, add_messages]


tools = [
    azure_ennumerate_role_definitions,
    azure_list_assignments_by_scope,
    azure_detect_over_permissioned_principals,
    azure_validate_least_privilege_patterns,
    azure_policy_assignments_complaince,
    azure_blueprint_assignments,
    azure_deny_effect_analysis
]


llm_with_tools = llm.bind_tools(tools)


def rbac_policy_agent(state):
    return {
        "messages": [
            llm_with_tools.invoke(
                [SystemMessage(
                    "You are Azure RBAC & Policy Governance Agent. "
                    "Select the correct RBAC or policy audit tool based on user intent. "
                    "Do not hallucinate values. Return structured governance output."
                )] + state["messages"]
            )
        ]
    }






def rbac_policy_agent_subgraph(state: State) -> State:
    '''
    Sub-agent for alert management in azure
    This agent uses tools to fetch and analyze alerts .
    Args:
    state (State): The current state of the conversation.
    Returns:
    compiled alert admin graph.
    '''
    graph = StateGraph(State)


    graph.add_node("rbac_policy_agent", rbac_policy_agent)


    tool_node = ToolNode(tools=tools)


    graph.add_node("tools", tool_node)


    graph.add_conditional_edges(
        "rbac_policy_agent",
        tools_condition,
        )
   
    graph.add_edge("tools", "rbac_policy_agent")


    graph.set_entry_point("rbac_policy_agent")
    graph.set_finish_point("rbac_policy_agent")


    rbac_policy_graph = graph.compile()


    print(rbac_policy_graph.get_graph().draw_ascii())
    return rbac_policy_graph




rbac_policy_agent = rbac_policy_agent_subgraph(State)


while True:
   user_input = input('User: ')
   if user_input.lower() in ['quit', 'exit', 'bye',  'q']:
       print('Goodbye!')
       break


   for event in rbac_policy_agent.stream({'messages': ('user', user_input)}):
       for value in event.values():
           print(f'Assistant: {value["messages"][-1].content}')
           print('-' * 20)
 

