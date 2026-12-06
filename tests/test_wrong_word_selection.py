import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from api.main_api import get_chose_word_list, select_unmastered_words


class FakeResponse:
    def __init__(self, data):
        self.data = data
        self.text = json.dumps(data)

    def json(self):
        return self.data


class WrongWordSelectionTests(unittest.TestCase):
    def setUp(self):
        self.task_type_patch = patch("api.main_api.PublicInfo.task_type", "ClassTask", create=True)
        self.task_type_patch.start()
        self.addCleanup(self.task_type_patch.stop)

    def test_word_list_uses_class_task_chose_word_endpoint(self):
        words = [{"word": "missed", "score": 4}]
        response = FakeResponse({"code": 1, "data": {"word_list": words}})
        session = SimpleNamespace(get=Mock(return_value=response))

        with patch("api.main_api.requests.get_session", return_value=session), \
                patch("api.main_api.create_timestamp", return_value=12345):
            self.assertEqual(get_chose_word_list(42), words)

        session.get.assert_called_once()
        args, kwargs = session.get.call_args
        self.assertTrue(args[0].endswith("ClassTask/ChoseWordList"))
        self.assertEqual(kwargs["params"]["task_id"], 42)
        self.assertEqual(kwargs["params"]["task_type"], 1)

    def test_only_under_ten_score_words_are_submitted_and_reset(self):
        entries = [
            {"course_id": "c1", "list_id": "u1", "word": "complete", "score": 10},
            {"course_id": "c1", "list_id": "u1", "word": "missed", "score": 7},
            {"word": "new", "score": 0},
        ]
        get_session = SimpleNamespace(get=Mock())
        post_session = SimpleNamespace(post=Mock(return_value=FakeResponse({"code": 1})))
        public_info = SimpleNamespace(course_id="fallback-course", now_unit="fallback-unit")

        with patch("api.main_api.get_chose_word_list", return_value=entries), \
                patch("api.main_api.requests.get_session", side_effect={
                    "class_task_request": get_session,
                    "rqs3_session": post_session,
                }.get), \
                patch("api.main_api.create_timestamp", return_value=12345), \
                patch("api.main_api.encrypt_md5", return_value="signed"):
            selected = select_unmastered_words(public_info, 42)

        self.assertEqual(selected, 2)
        args, kwargs = post_session.post.call_args
        self.assertTrue(args[0].endswith("ClassTask/SubmitChoseWord"))
        payload = json.loads(kwargs["data"])
        self.assertEqual(payload["chose_err_item"], 1)
        self.assertEqual(payload["reset_chose_words"], 1)
        self.assertEqual(payload["word_map"], {
            "c1:u1": ["missed"],
            "fallback-course:fallback-unit": ["new"],
        })

    def test_all_mastered_words_skip_the_submit_request(self):
        session = SimpleNamespace(post=Mock())
        public_info = SimpleNamespace(course_id="c1", now_unit="u1")

        with patch("api.main_api.get_chose_word_list", return_value=[
                {"course_id": "c1", "list_id": "u1", "word": "done", "score": 10}
        ]), patch("api.main_api.requests.get_session", return_value=session):
            self.assertEqual(select_unmastered_words(public_info, 42), 0)

        session.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
