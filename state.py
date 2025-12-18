from aiogram.fsm.state import StatesGroup, State


class AdminStates(StatesGroup):
    await_subject_title = State()


class CreateTopicState(StatesGroup):
    choosing_subject = State()
    entering_topic_title = State()


class SubjectActionState(StatesGroup):
    choosing_subject = State()


class TopicStates(StatesGroup):
    adding_topic = State()
    editing_subject = State()


class CreateQuizState(StatesGroup):
    entering_correct_option = State()
    entering_options = State()
    entering_options_count = State()
    entering_quiz_title = State()
    choosing_subject = State()
    choosing_topic = State()
    entering_question = State()
    entering_num_options = State()
    entering_answers = State()
    confirming_quiz = State()


class ManageQuizState(StatesGroup):
    choosing_quiz = State()
    choosing_action = State()
    editing_question = State()
    editing_answer = State()
    confirming_answer = State()


class CreateQuestionState(StatesGroup):
    entering_question = State()
    entering_options_count = State()
    entering_option_text = State()
    confirm_option = State()
    choosing_correct_option = State()
    confirm_question = State()


class EditQuestionState(StatesGroup):
    choosing_action = State()
    editing_question_text = State()
    choosing_option = State()
    editing_option_text = State()


class QuestionState(StatesGroup):
    entering_question_text = State()
    entering_option_count = State()
    entering_option_text = State()
    confirm_options = State()
    choose_correct_option = State()

class CreateQuiz(StatesGroup):
    waiting_for_title = State()

class QuizSolveState(StatesGroup):
    solving = State()
