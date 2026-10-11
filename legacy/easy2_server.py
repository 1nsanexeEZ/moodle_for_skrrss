import sys
import os
import threading
import time
import socket
import webbrowser
from tkinter import messagebox

def resource_path(relative_path):
    """Получение абсолютного пути к ресурсам"""
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

def run_flask_server():
    """Запуск Flask сервера в отдельном ПОТОКЕ"""
    # Импортируем внутри функции
    from flask import Flask, request, jsonify
    from flask_socketio import SocketIO
    
    app = Flask(__name__)
    
    # Используем threading для совместимости
    socketio = SocketIO(
        app, 
        cors_allowed_origins="*",
        async_mode='threading',
        logger=True,
        engineio_logger=True,
        ping_timeout=60,
        ping_interval=25
    )
    
    # Ваша функция get_server_info
    def get_server_info():
        def get_ip():
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.connect(('10.255.255.255', 1))
                IP = s.getsockname()[0]
            except Exception:
                IP = '127.0.0.1'
            finally:
                s.close()
            return IP
        
        local_ip = get_ip()
        print("=" * 50)
        print(f"Flask сервер запущен на:")
        print(f"Локальный доступ: http://127.0.0.1:5000")
        print(f"Сетевой доступ:   http://{local_ip}:5000")
        print("=" * 50)
        return local_ip
    
    # Ваши маршруты (сохраняем как есть)
    @app.route('/')
    def home():
        return jsonify({"message": "Сервер работает!", "status": "success"})

    @app.route('/api/ip', methods=['POST'])
    def find_ip():
        try:
            data = request.get_json()
            if not data:
                return jsonify({"error": "No data received", "status": "error"}), 400
            if not isinstance(data, dict):
                return jsonify({"error": "Data must be a dictionary", "status": "error"}), 400
            
            socketio.emit('ip_address', get_server_info())
            return jsonify({"status": "success"}), 200
        except Exception as e:
            return jsonify({"error": f"Server error: {str(e)}", "status": "error"}), 500
        
    @app.route('/api/data', methods=['POST'])
    def receive_data():
        try:
            data = request.get_json()
            if not data:
                return jsonify({"error": "No data received", "status": "error"}), 400
            if not isinstance(data, dict):
                return jsonify({"error": "Data must be a dictionary", "status": "error"}), 400
            
            socketio.emit('student_data', data)
            return jsonify({"status": "success"}), 200
        except Exception as e:
            return jsonify({"error": f"Server error: {str(e)}", "status": "error"}), 500
            
    @app.route('/api/test', methods=['POST'])
    def receive_test():
        try:
            data = request.get_json()
            if not data:
                return jsonify({"error": "No user data"}), 400
            
            required_fields = ['name']
            for field in required_fields:
                if field not in data:
                    return jsonify({"error": f"Missing required field: {field}", "status": "error"}), 400
                
            socketio.emit('init_request', data)    
            return jsonify({"status": "success"}), 200
        except Exception as e:
            return jsonify({"error": f"Error processing user data: {str(e)}", "status": "error"}), 500
    
    @app.route('/api/start', methods=['POST'])
    def start_test():
        try:
            data = request.get_json()
            if not data:
                return jsonify({"error": "No user data"}), 400
            
            required_fields = ['name']
            for field in required_fields:
                if field not in data:
                    return jsonify({"error": f"Missing required field: {field}", "status": "error"}), 400
                
            socketio.emit('start_request', data)    
            return jsonify({"status": "success"}), 200
        except Exception as e:
            return jsonify({"error": f"Error processing user data: {str(e)}", "status": "error"}), 500
    
    @socketio.on('connect')
    def handle_connect():
        print(f"[SERVER] Клиент подключился")
    
    @socketio.on('disconnect')
    def handle_disconnect():
        print(f"[SERVER] Клиент отключился")
    
    print("[SERVER] Запуск Flask сервера на порту 5000...")
    
    try:
        socketio.run(
            app, 
            host='0.0.0.0', 
            port=5000, 
            debug=False, 
            use_reloader=False,
            allow_unsafe_werkzeug=True
        )
    except Exception as e:
        print(f"[SERVER] Ошибка: {e}")

def run_gui_client():
    """Запуск GUI клиента"""
    time.sleep(2)  # Ждем запуска сервера
    
    import customtkinter as ctk
    import socketio
    import requests
    
    class Server(ctk.CTk):
        def __init__(self):
            super().__init__()
            self.state('zoomed')
            self.title('Easy2 Server')
            self.geometry(f"800x600")
            self.resizable(width=True, height=True)
            ctk.set_appearance_mode('dark')
            self.data = None
            self.sio = socketio.Client()
            self.setup_websocket()
            self.setup_ui()

        def set_ip(self, ip):
            self.status_var.set(f"Статус: Сервер запущен на ip: {ip}")
            
        def setup_ui(self):
            self.status_var = ctk.StringVar(value="Статус: Подключается...")
            self.students_tab = StudentFrame(master=self, title='Список тестируемых')
            self.students_tab.grid(row=0, column=0, sticky="nws", padx=10, pady=10)
            
            status_label = ctk.CTkLabel(self, textvariable=self.status_var)
            status_label.grid(row=1, column=0, pady=5, columnspan=2)
            
            self.grid_rowconfigure(0, weight=1)
            self.grid_columnconfigure(1, weight=1)

        def setup_websocket(self):
            @self.sio.event
            def connect():
                self.after(0, lambda: self.status_var.set(f"Статус: Сервер запущен"))
                self.after(1, lambda: requests.post(f"http://localhost:5000/api/ip", json={'ip': 'filler'}))
                print("Connected to server")
            
            @self.sio.event
            def disconnect():
                self.after(0, lambda: self.status_var.set("Статус: Отключено"))
                print("Disconnected from server")
            
            @self.sio.on('init_request')
            def on_new_request(data):
                self.after(0, self.add_new_student, data)

            @self.sio.on('ip_address')
            def on_new_request(data):
                self.after(0, self.set_ip, data)

            @self.sio.on('student_data')
            def on_new_request(data):
                if self.data != data:
                    self.after(0, self.update_student, data)
                    self.data = data
            
            @self.sio.on('start_request')
            def on_new_request(data):
                self.after(0, self.start_test, data)
            
            def connect_ws():
                try:
                    self.sio.connect('http://localhost:5000')
                    self.sio.wait()
                except Exception as e:
                    self.after(0, lambda: self.status_var.set(f"Ошибка: {e}"))
            
            threading.Thread(target=connect_ws, daemon=True).start()
        
        def add_new_student(self, data):
            self.students_tab.place_button(self.students_tab.student_counter, data)
        
        def start_test(self, data):
            for i in self.students_tab.students_list:
                if i.get('name') == data.get('name'):
                    list_index = self.students_tab.students_list.index(i)
                    self.students_tab.students_list[list_index]['time'] = data.get('time')
                    self.students_tab.students_list[list_index]['variant'] = data.get('variant')
                    for index, button in enumerate(self.students_tab.button_list):
                        if index == list_index and data.get('result') != 'СПИСАЛ':
                            button.configure(fg_color='#5D9B9B')

        def update_student(self, data):
            if self.students_tab:
                for i in self.students_tab.students_list:
                    if i.get('name') == data.get('name'):
                        list_index = self.students_tab.students_list.index(i)
                        
                        # Обновляем все данные
                        self.students_tab.students_list[list_index] = data
                        
                        # Обновляем цвет кнопки
                        for index, button in enumerate(self.students_tab.button_list):
                            if index == list_index:
                                if data.get('practice_flag'):
                                    button.configure(fg_color="#9900FF")
                                elif data.get('result') == 'СПИСАЛ':
                                    button.configure(fg_color='#C41E3A')
                                elif data.get('result') or data.get('result') == 0:
                                    button.configure(fg_color='#5D9B9B')
                                else:
                                    button.configure(fg_color='gray')

        def open_student(self, number, students_list):
            for index, button in enumerate(self.students_tab.button_list):
                if index == number:
                    button.configure(fg_color='#3B8ED0')
            self.student_info = StudentInfo(master=self, number=number, students_list=students_list)
            self.student_info.grid(row=0, column=1, sticky="nsew", padx=10, pady=10)
            print(f"Открыт студент #{number + 1}")
    
    class StudentFrame(ctk.CTkScrollableFrame):
        def __init__(self, master, title):
            super().__init__(master, label_text=title)
            self.student_counter = 0
            self.button_list = []
            self.students_list = []
            self.scum_flag = False

        def place_button(self, student_counter, request_data):
            fio = request_data.get('name')
            if len(self.students_list) == 0:
                self.student_button = ctk.CTkButton(
                    self, 
                    text=f"{student_counter + 1}. {fio}", 
                    width=190, 
                    height=40,
                    command=lambda i=student_counter: self.open_student(i)
                )
                self.student_button.grid(row=student_counter, column=0, sticky='w', pady=(5, 0), padx=5)
                self.button_list.append(self.student_button)
                self.students_list.append({
                    "name": fio,
                    "result": None,
                    "questions": None,
                    "variant": None,
                    "time": None
                })
                self.student_counter += 1
            else:
                for student in self.students_list:
                    if student.get('name') == fio:
                        messagebox.showwarning(title='Попытка подключения',
                                            message=f'Обнаружена попытка подключения тестируемого {fio}, который ранее подключался')
                        self.scum_flag = True
                if not self.scum_flag:
                    self.student_button = ctk.CTkButton(
                        self, 
                        text=f"{student_counter + 1}. {fio}", 
                        width=190, 
                        height=40,
                        command=lambda i=student_counter: self.open_student(i)
                    )
                    self.student_button.grid(row=student_counter, column=0, sticky='w', pady=(5, 0), padx=5)
                    self.button_list.append(self.student_button)
                    self.students_list.append({
                        "name": fio,
                        "result": None,
                        "questions": None,
                        "variant": None,
                        "time": None
                    })
                    self.student_counter += 1
                self.scum_flag = False

        def open_student(self, i):
            app.open_student(number=i, students_list=self.students_list)
    
    class StudentInfo(ctk.CTkFrame):
        def __init__(self, master, number, students_list):
            super().__init__(master)
            
            # Основной контейнер с прокруткой
            self.main_container = ctk.CTkScrollableFrame(self, width=550, height=500)
            self.main_container.pack(fill="both", expand=True, padx=10, pady=10)
            
            current_data = students_list[number]
            
            # Проверяем, есть ли флаг практики
            if current_data.get('practice_flag'):
                self.display_practice_tasks(current_data)
            elif not current_data.get('result') and current_data.get('time'):
                self.display_test_info(current_data, completed=False)
            elif current_data.get('result'):
                self.display_test_info(current_data, completed=True)
            else:
                self.display_waiting()
        
        def display_practice_tasks(self, data):
            """Отображение практических заданий"""
            name = data.get('name', 'Неизвестный')
            task_type = data.get('task_type', 'practice')
            
            # Заголовок
            header = ctk.CTkFrame(self.main_container)
            header.pack(fill="x", pady=(0, 20))
            
            ctk.CTkLabel(header, 
                        text=f"Практические задания",
                        font=('Arial', 26, 'bold')).pack(pady=5)
            
            ctk.CTkLabel(header,
                        text=f"Курсант: {name} | РМ: {task_type.upper()}",
                        font=('Arial', 16)).pack(pady=5)
            
            # Поиск всех заданий
            task_keys = [key for key in data.keys() if key.startswith('task') and key[4:].isdigit()]
            task_keys.sort(key=lambda x: int(x[4:]))
            
            if task_keys:
                # Статистика
                stats_frame = ctk.CTkFrame(self.main_container)
                stats_frame.pack(fill="x", pady=(0, 15))
                
                total_tasks = len(task_keys)
                completed_tasks = sum(1 for key in task_keys 
                                    if isinstance(data[key], list) and 
                                    len(data[key]) >= 2 and 
                                    data[key][1] == True)
                
                ctk.CTkLabel(stats_frame,
                            text=f"Всего заданий: {total_tasks} | Выполнено: {completed_tasks}",
                            font=('Arial', 14)).pack(pady=5)
                
                # Список заданий
                tasks_frame = ctk.CTkFrame(self.main_container)
                tasks_frame.pack(fill="both", expand=True)
                
                for i, task_key in enumerate(task_keys, 1):
                    task_data = data[task_key]
                    
                    if isinstance(task_data, list) and len(task_data) >= 3:
                        self.create_task_row(tasks_frame, i, task_data)
            else:
                ctk.CTkLabel(self.main_container,
                            text="Нет данных о заданиях",
                            font=('Arial', 16),
                            text_color='gray').pack(pady=50)
        
        def create_task_row(self, parent, task_num, task_data):
            """Создает строку с информацией о задании"""
            task_name, task_status, task_time = task_data[0], task_data[1], task_data[2]
            
            task_row = ctk.CTkFrame(parent)
            task_row.pack(fill="x", pady=4, padx=5)
            
            # Номер задания
            ctk.CTkLabel(task_row, 
                        text=f"{task_num}.", 
                        width=40,
                        font=('Arial', 14)).grid(row=0, column=0, padx=5)
            
            # Индикатор статуса
            status_frame = ctk.CTkFrame(task_row, width=30, height=30)
            status_frame.grid(row=0, column=1, padx=5)
            status_frame.grid_propagate(False)
            
            status_color = "#4CAF50" if task_status == True else "#F44336"
            status_label = ctk.CTkLabel(status_frame, 
                                    text="✓" if task_status == True else "✗",
                                    text_color="white",
                                    font=('Arial', 16, 'bold'),
                                    width=28,
                                    height=28,
                                    fg_color=status_color,
                                    corner_radius=14)
            status_label.place(relx=0.5, rely=0.5, anchor="center")
            
            # Название задания
            ctk.CTkLabel(task_row, 
                        text=task_name,
                        anchor="w",
                        font=('Arial', 14)).grid(row=0, column=2, padx=10, sticky="w")
            
            # Время выполнения
            time_frame = ctk.CTkFrame(task_row)
            time_frame.grid(row=0, column=3, padx=5, sticky="e")
            
            ctk.CTkLabel(time_frame,
                        text="⏱️",
                        font=('Arial', 14)).pack(side="left", padx=(0, 5))
            
            ctk.CTkLabel(time_frame,
                        text=str(task_time),
                        font=('Arial', 14)).pack(side="left")
        
        def display_test_info(self, data, completed=True):
            """Отображение информации о тесте"""
            if data.get('result') == 'СПИСАЛ':
                self.passed_label = ctk.CTkLabel(self.main_container, 
                                            text='ПОЙМАН НА ОШИБКЕ', 
                                            font=('Arial', 35, 'bold'), 
                                            text_color='red')
                self.passed_label.pack(pady=20)
            elif completed:
                self.passed_label = ctk.CTkLabel(self.main_container, 
                                            text='ТЕСТ ПРОЙДЕН!', 
                                            font=('Arial', 35, 'bold'), 
                                            text_color='green')
                self.passed_label.pack(pady=10)
                
                self.score_label = ctk.CTkLabel(self.main_container, 
                                            text=f'{data.get("result")} из {data.get("questions")}', 
                                            font=('Arial', 25, 'bold'))
                self.score_label.pack(pady=5)
            
            self.variant_label = ctk.CTkLabel(self.main_container, 
                                            text=f'Вариант: {data.get("variant", "Не указан")}', 
                                            font=('Arial', 20, 'bold'))
            self.variant_label.pack(pady=5)
            
            self.time_label = ctk.CTkLabel(self.main_container, 
                                        text=f'Время: {data.get("time", "Не указано")}', 
                                        font=('Arial', 20, 'bold'))
            self.time_label.pack(pady=5)
        
        def display_waiting(self):
            """Отображение состояния ожидания"""
            ctk.CTkLabel(self.main_container,
                        text="Ожидание данных...",
                        font=('Arial', 20),
                        text_color='gray').pack(pady=50)

    
    # Запускаем GUI
    app = Server()
    def on_closing():
        if messagebox.askokcancel("Выход", "Вы действительно хотите выйти?"):
            app.destroy()
    app.protocol("WM_DELETE_WINDOW", on_closing)
    app.mainloop()
    
def check_port_in_use(port):
    """Проверяет, занят ли порт"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('localhost', port)) == 0

def main():
    """Главная функция"""
    print("=" * 50)
    print("Easy2 Testing System")
    print("=" * 50)
    
    # Проверяем порт
    if check_port_in_use(5000):
        print("[INFO] Сервер уже запущен на порту 5000")
    else:
        print("[INFO] Запуск сервера в отдельном потоке...")
        server_thread = threading.Thread(target=run_flask_server, daemon=True)
        server_thread.start()
        print("[INFO] Ожидание запуска сервера...")
        time.sleep(3)
    
    # Запускаем GUI
    print("[INFO] Запуск интерфейса...")
    run_gui_client()

if __name__ == '__main__':
    main()