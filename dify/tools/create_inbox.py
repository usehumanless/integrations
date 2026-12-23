from dify_plugin import Tool
from inbox import create


class CreateInbox(Tool):
    def _invoke(self, tool_parameters):
        result = create(
            self.runtime.credentials["api_key"],
            require_approval=tool_parameters.get("require_approval", False),
        )
        yield self.create_json_message(result)
