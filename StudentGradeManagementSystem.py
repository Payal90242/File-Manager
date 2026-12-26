def calculate_grade(percentage):
    if percentage >= 90:
        return "A+"
    elif percentage >= 80:
        return "A"
    elif percentage >= 70:
        return "B"
    elif percentage >= 60:
        return "C"
    elif percentage >= 50:
        return "D"
    elif percentage >= 33:
        return "E"
    else:
        return "F"


def get_valid_marks(subject):
    while True:
        try:
            marks = float(input(f"Enter marks for {subject} (0-100): "))
            if 0 <= marks <= 100:
                return marks
            print("Invalid input: marks must be between 0 and 100.")
        except ValueError:
            print("Invalid input: please enter numbers only.")


def get_student_count():
    while True:
        try:
            count = int(input("How many student records do you want to add? "))
            if count > 0:
                return count
            print("Invalid input: please enter a number greater than 0.")
        except ValueError:
            print("Invalid input: please enter a whole number.")


def main():
    subjects = ["Maths", "Reasoning", "English", "IT", "GA"]
    students = []

    count = get_student_count()

    for i in range(1, count + 1):
        print(f"\n--- Student {i} ---")
        name = input("Name: ").strip()
        roll_no = f"26IT{i:03d}"

        marks_list = [get_valid_marks(sub) for sub in subjects]
        total = sum(marks_list)
        percentage = total / len(subjects)
        grade = calculate_grade(percentage)
        passed_all = all(m >= 33 for m in marks_list)
        status = "PASS" if passed_all else "FAIL"

        students.append({
            "roll_no": roll_no,
            "name": name,
            "total": total,
            "percentage": percentage,
            "grade": grade if passed_all else "F",
            "status": status,
        })

    print("\n=== Result Sheet ===")
    print(f"{'Roll No':<10}{'Name':<15}{'Total':<10}{'%':<8}{'Grade':<8}{'Status'}")
    print("-" * 58)
    for s in students:
        print(
            f"{s['roll_no']:<10}{s['name']:<15}{s['total']:<10.1f}"
            f"{s['percentage']:<8.2f}{s['grade']:<8}{s['status']}"
        )


if __name__ == "__main__":
    main()
