# Для створення адаптивного веб-сайту з розрахунком розкладу занять, я пропоную використовувати фреймворк Flask для backend,
# оскільки він простий і легкий. Для фронтенду можна використовувати HTML/CSS з Bootstrap для адаптивності.
# Для самого розрахунку розкладу використаємо бібліотеку PuLP для моделювання задачі як лінійного програмування (оптимізації),
# оскільки це класична задача планування з обмеженнями.

# Спочатку встановіть необхідні бібліотеки (якщо потрібно):
# pip install flask pulp

from flask import Flask, render_template, request, jsonify
import pulp
import json

app = Flask(__name__)

# Визначення констант
COURSES = 4  # Кількість курсів
REGULAR_PAIRS = 5  # Пари для звичайних предметів
SCHOOL_PAIRS = 6  # Пари для шкільних предметів
DAYS_PER_WEEK = 5  # Припустимо 5 днів на тиждень
TIME_SLOTS_PER_DAY = 8  # Припустимо 8 можливих слотів на день (з 8:00 до 15:00, наприклад)

# Приклад даних: предмети для кожного курсу
# Кожен курс має список предметів з типом ('regular' або 'school') і кількістю пар на тиждень
subjects = {
    1: [('Math', 'regular', 3), ('Physics', 'school', 4)],  # Приклад: 3 пари Math, 4 пари Physics
    2: [('Chemistry', 'regular', 2), ('Biology', 'school', 3)],
    3: [('History', 'regular', 4), ('Literature', 'school', 2)],
    4: [('Art', 'regular', 3), ('Music', 'school', 4)],
}

# Викладачі: ім'я, курси які можуть викладати (всі, але не одночасно), доступні слоти
# Доступні слоти: список tuple (day, slot) де day=0-4 (пон-пт), slot=0-7
teachers = {
    'Teacher1': {'courses': [1, 2, 3, 4],
                 'availability': [(d, s) for d in range(DAYS_PER_WEEK) for s in range(TIME_SLOTS_PER_DAY)],
                 'part_time': False},
    'Teacher2': {'courses': [1, 2], 'availability': [(d, s) for d in range(DAYS_PER_WEEK) for s in range(3, 6)],
                 'part_time': True},  # Сумісник, тільки з 11:00 до 13:00 (слоти 3-5)
    # Додайте більше викладачів
}


# Функція для генерації розкладу
def generate_schedule():
    # Моделювання задачі як Integer Linear Programming з PuLP
    prob = pulp.LpProblem("Schedule_Optimization", pulp.LpMinimize)

    # Змінні: x[course][subject][day][slot][teacher] = 1 якщо пара призначена
    x = {}
    for course in range(1, COURSES + 1):
        for subj_name, subj_type, weekly_pairs in subjects[course]:
            max_pairs = REGULAR_PAIRS if subj_type == 'regular' else SCHOOL_PAIRS
            x[course, subj_name] = pulp.LpVariable.dicts(f"x_{course}_{subj_name}",
                                                         ((d, s, t) for d in range(DAYS_PER_WEEK)
                                                          for s in range(TIME_SLOTS_PER_DAY)
                                                          for t in teachers),
                                                         cat='Binary')

    # Обмеження 1: Кількість пар на тиждень для кожного предмету
    for course in range(1, COURSES + 1):
        for subj_name, _, weekly_pairs in subjects[course]:
            prob += pulp.lpSum(x[course, subj_name][d, s, t] for d in range(DAYS_PER_WEEK)
                               for s in range(TIME_SLOTS_PER_DAY) for t in teachers) == weekly_pairs

    # Обмеження 2: Не більше однієї пари в слот для курсу
    for course in range(1, COURSES + 1):
        for d in range(DAYS_PER_WEEK):
            for s in range(TIME_SLOTS_PER_DAY):
                prob += pulp.lpSum(x[course, subj_name][d, s, t] for subj_name, _, _ in subjects[course]
                                   for t in teachers) <= 1

    # Обмеження 3: Викладач не викладає одночасно (в одному слоті на різних курсах)
    for t in teachers:
        for d in range(DAYS_PER_WEEK):
            for s in range(TIME_SLOTS_PER_DAY):
                prob += pulp.lpSum(x[course, subj_name][d, s, t] for course in range(1, COURSES + 1)
                                   for subj_name, _, _ in subjects[course]) <= 1

    # Обмеження 4: Викладач може викладати тільки на своїх курсах і в доступні слоти
    for t, data in teachers.items():
        for course in range(1, COURSES + 1):
            if course not in data['courses']:
                for subj_name, _, _ in subjects[course]:
                    for d in range(DAYS_PER_WEEK):
                        for s in range(TIME_SLOTS_PER_DAY):
                            prob += x[course, subj_name][d, s, t] == 0
            else:
                for subj_name, _, _ in subjects[course]:
                    for d in range(DAYS_PER_WEEK):
                        for s in range(TIME_SLOTS_PER_DAY):
                            if (d, s) not in data['availability']:
                                prob += x[course, subj_name][d, s, t] == 0

    # Обмеження 5: Не більше max_pairs пар на день для предмету (5 або 6)
    for course in range(1, COURSES + 1):
        for subj_name, subj_type, _ in subjects[course]:
            max_pairs = REGULAR_PAIRS if subj_type == 'regular' else SCHOOL_PAIRS
            for d in range(DAYS_PER_WEEK):
                prob += pulp.lpSum(
                    x[course, subj_name][d, s, t] for s in range(TIME_SLOTS_PER_DAY) for t in teachers) <= max_pairs

    # Мета: Мінімізувати щось, наприклад, загальне навантаження (або просто знайти feasible рішення)
    prob += 0  # Просто знайти рішення

    # Розв'язок
    status = prob.solve(pulp.PULP_CBC_CMD(msg=0))

    if status != pulp.LpStatusOptimal:
        return None  # Неможливо створити розклад

    # Збір розкладу
    schedule = {course: {d: {s: None for s in range(TIME_SLOTS_PER_DAY)} for d in range(DAYS_PER_WEEK)} for course in
                range(1, COURSES + 1)}
    for course in range(1, COURSES + 1):
        for subj_name, _, _ in subjects[course]:
            for d in range(DAYS_PER_WEEK):
                for s in range(TIME_SLOTS_PER_DAY):
                    for t in teachers:
                        if pulp.value(x[course, subj_name][d, s, t]) == 1:
                            schedule[course][d][s] = f"{subj_name} ({t})"

    return schedule


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/generate', methods=['POST'])
def generate():
    schedule = generate_schedule()
    if schedule is None:
        return jsonify({'error': 'Неможливо створити розклад з поточними обмеженнями.'})
    return jsonify(schedule)


if __name__ == '__main__':
    app.run(debug=True)