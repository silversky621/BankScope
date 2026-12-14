import unittest
from unittest import mock

import requests

import chatbot_service


class FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body

    def json(self):
        return self._body


def ok(text):
    return FakeResponse(200, {"candidates": [{"content": {"parts": [{"text": text}]}}]})


def error(status_code, status):
    return FakeResponse(status_code, {"error": {"code": status_code, "status": status, "message": "x"}})


@mock.patch.object(chatbot_service, "GEMINI_API_KEY", "test-key")
@mock.patch.object(chatbot_service, "GEMINI_MODEL", "model-a")
@mock.patch.object(chatbot_service, "GEMINI_FALLBACK_MODELS", "model-b, model-c,model-a")
class GenerateFallbackTest(unittest.TestCase):
    def called_models(self, post):
        return [c.args[0].split("/models/")[1].split(":")[0] for c in post.call_args_list]

    def test_busy_model_falls_back_to_next(self):
        with mock.patch.object(chatbot_service.requests, "post", side_effect=[error(503, "UNAVAILABLE"), ok("답")]) as post:
            self.assertEqual(chatbot_service._generate("질문"), "답")
        self.assertEqual(self.called_models(post), ["model-a", "model-b"])

    def test_timeout_and_rate_limit_also_fall_back(self):
        side = [requests.Timeout("slow"), error(429, "RESOURCE_EXHAUSTED"), ok("세 번째")]
        with mock.patch.object(chatbot_service.requests, "post", side_effect=side) as post:
            self.assertEqual(chatbot_service._generate("질문"), "세 번째")
        self.assertEqual(self.called_models(post), ["model-a", "model-b", "model-c"])

    def test_key_problem_stops_without_trying_other_models(self):
        with mock.patch.object(chatbot_service.requests, "post", return_value=error(403, "PERMISSION_DENIED")) as post:
            self.assertIsNone(chatbot_service._generate("질문"))
        self.assertEqual(post.call_count, 1)

    def test_all_models_busy_returns_none_once_each(self):
        with mock.patch.object(chatbot_service.requests, "post", return_value=error(503, "UNAVAILABLE")) as post:
            self.assertIsNone(chatbot_service._generate("질문"))
        self.assertEqual(self.called_models(post), ["model-a", "model-b", "model-c"])

    def test_key_goes_in_header_not_url(self):
        with mock.patch.object(chatbot_service.requests, "post", return_value=ok("답")) as post:
            chatbot_service._generate("질문")
        url = post.call_args.args[0]
        self.assertNotIn("test-key", url)
        self.assertEqual(post.call_args.kwargs["headers"], {"x-goog-api-key": "test-key"})

    def test_chat_response_shows_message_when_all_fail(self):
        with mock.patch.object(chatbot_service, "_load_products", return_value=""), \
                mock.patch.object(chatbot_service.requests, "post", return_value=error(503, "UNAVAILABLE")):
            reply = chatbot_service.get_chat_response(987654, "적금 추천", get_db_cursor=None)
        self.assertEqual(reply["sender"], "bot")
        self.assertIn("잠시 후 다시 시도", reply["content"])


if __name__ == "__main__":
    unittest.main()
