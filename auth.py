from langgraph_sdk import Auth


auth = Auth()


@auth.authenticate
async def authenticate(headers: dict) -> str:
    return "test-user"
