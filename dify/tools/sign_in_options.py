from dify_plugin import Tool
from sign_in import sign_in_options


class SignInOptions(Tool):
    def _invoke(self, tool_parameters):
        result = sign_in_options(
            self.runtime.credentials["api_key"],
            tool_parameters["identity_id"],
            tool_parameters["origin"],
        )
        yield self.create_json_message(result)
