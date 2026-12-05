from backend.models.schemas import GeneratedBundle

class QuizEvaluatorAgent:
    name="quiz_evaluator"
    def grade(self,bundle: dict,answers: dict[str,int]) -> dict:
        questions=bundle.get("questions",[]);details=[];correct=0
        for question in questions:
            chosen=answers.get(question["id"]);is_correct=chosen==question["correct_index"]
            correct+=int(is_correct)
            details.append({"question_id":question["id"],"correct":is_correct,"chosen_index":chosen,
              "correct_index":question["correct_index"],"explanation":question["explanation"],"citations":question["citations"]})
        total=len(questions)
        return {"score":correct,"total":total,"percent":round(100*correct/total,1) if total else 0,
                "feedback":"Review cited explanations for missed questions." if correct<total else "All answers correct. Review the cited material to reinforce retention.","details":details}

    def validate_bundle(self,bundle: dict) -> GeneratedBundle:
        return GeneratedBundle.model_validate(bundle)
