import customtkinter as ctk
import json
import re
from tkinter import filedialog, messagebox
import threading
import time
from PIL import Image
import pyautogui
import sys
from werkzeug.security import check_password_hash
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.backends import default_backend
import base64
import hashlib
import ast
import datetime
import os
import ctypes
import requests
from io import BytesIO

def get_scale_factor():
    try:
        hdc = ctypes.windll.user32.GetDC(0)
        dpi_x = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)
        scale_factor = dpi_x / 96
        ctypes.windll.user32.ReleaseDC(0, hdc)
        return scale_factor

    except Exception as e:
        raise e

class TestPlayer(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")

        self.width, self.height = pyautogui.size()
        self.title('Easy2')
        self.state('zoomed')
        self.overrideredirect(True)
        self.scale_factor = get_scale_factor()
        ctk.set_window_scaling(1 / self.scale_factor)
        ctk.set_widget_scaling(1 / self.scale_factor)
        self.geometry(f"{self.width}x{self.height}")
        self.resizable(width=False, height=False)

        self.questions = []
        self.entries = []
        self.checkboxes = []
        self.tab_buttons = []
        self.score = 0
        self.correct_counter = 0
        self.questions_counter = 0
        self.passed_flag = False
        self.server_flag = False

        self.canvas = ctk.CTkCanvas(self, height=32)
        self.canvas.config(bg='#2b2b2b', highlightbackground='#2b2b2b')
        self.canvas.pack(side='top', fill='x')

        self.tab_frame = ctk.CTkFrame(self.canvas)
        
        self.canvas.create_window((0, 0), window=self.tab_frame, anchor='nw')

        self.scrollbar = ctk.CTkScrollbar(self, orientation='horizontal', command=self.on_scroll)
        self.scrollbar.pack(side='top', fill='x')

        self.canvas.configure(xscrollcommand=self.scrollbar.set)

        self.tab_frame.bind('<Configure>', self.on_frame_configure)

        self.content_frame = ctk.CTkFrame(self)
        self.content_frame.pack(side='top', fill='both', expand=True)
        
        self.load_button = ctk.CTkButton(self, text='Загрузить тест', command=self.load_test)
        self.load_button.place(relx=0.45, rely=0.5)

        self.s_practice_button = ctk.CTkButton(self, text='Перейти к практике', command=lambda: self.practice())
        self.s_practice_button.place(relx=0.45, rely=0.55)

        self.exit_button = ctk.CTkButton(self, text='Выйти', command=sys.exit)
        self.exit_button.place(relx=0.45, rely=0.6)

        self.timer_label = ctk.CTkLabel(master=self, text='00:00:00', font=('Arial', 36, 'bold'), fg_color='#2b2b2b')
        self.timer_label.place(relx=0.1, rely=0.9)

        self.fio = ctk.CTkInputDialog(title='Easy2', text='Фамилия И.О.').get_input()
        self.ip = f'http://{ctk.CTkInputDialog(title='Easy2', text='ip-адрес сервера').get_input()}:5000'
        try:
            self.test_data = {
                        "name": self.fio
                    }
            response = requests.post(f"{self.ip}/api/test", json=self.test_data)
            response_data = response.json()
            if response_data['status'] == 'success':
                self.server_flag = True
                messagebox.showinfo(title='Easy2', message=f'Соединение с {self.ip} установлено. Code: {response.status_code}')
            else:
                messagebox.showerror(title='Ошибка сервера', message='Сервер Easy2 не доступен. Результат сохранится локально')
        except Exception as e:
            messagebox.showerror(title='Ошибка сервера', message=f'Сервер Easy2 не доступен. Результат сохранится локально, Ошибка: {e}')
            pass
        

        if not self.fio:
            sys.exit()

        self.bad_guy_check = threading.Thread(target=self.bad_guy_alert)
        self.timer = threading.Thread(target=self.timer_function)

        messagebox.showwarning(title='Внимание', message=('Программа отслеживает любую попытку свернуть тест или открыть что-то в фоне. ' 
                                                          'Будьте осторожны! Даже случайное нажатие на "Пуск"' 
                                                          'будет расценено как попытка списать.'))
    def timer_function(self):
        self.timer_label.configure(text=time.strftime('%H:%M:%S', time.gmtime(self.time)))

        while(True):
            time.sleep(1)
            if self.passed_flag:
                break
            self.time -= 1
            self.timer_label.configure(text=time.strftime('%H:%M:%S', time.gmtime(self.time)))
            if self.time == 0:
                for widget in self.tab_frame.winfo_children():
                    widget.destroy()

                for widget in self.content_frame.winfo_children():
                    widget.destroy()

                self.passed_label = ctk.CTkLabel(master=self.content_frame, text=f'Время вышло\n Результат: {self.score} из {len(self.questions)}', font=('Arial', 72, 'bold'))
                self.passed_label.pack(side='top', pady=100)
                self.passed_flag = True
                break

    def bad_guy_alert(self):
        time.sleep(1)
        coordinates_pool_x = []
        coordinates_pool_x.append(self.width - 60)
        coordinates_pool_x.append(int(self.width*0.8))
        coordinates_pool_y = []
        coordinates_pool_y.append(self.height - 20)
        coordinates_pool_y.append(int(self.height*0.5))

        while(not self.passed_flag):
            time.sleep(0.4)
            screenshot = pyautogui.screenshot()
            for check in range(2):
                if screenshot.getpixel((coordinates_pool_x[check], coordinates_pool_y[check])) != (43,43,43):
                    for widget in self.tab_frame.winfo_children():
                        widget.destroy()

                    for widget in self.content_frame.winfo_children():
                        widget.destroy()

                    ctk.set_appearance_mode('light')
                    self.timer_label.configure(fg_color='#dbdbdb')
                    self.canvas.config(bg='#dbdbdb', highlightbackground='#dbdbdb')
                    self.passed_fio = ctk.CTkLabel(master=self.content_frame, text=self.fio, font=('Arial', 72, 'bold'), text_color='red')
                    self.passed_fio.pack(side='top', pady=100)
                    self.passed_label = ctk.CTkLabel(master=self.content_frame, text='ПОЙМАН НА ОШИБКЕ', font=('Arial', 72, 'bold'), text_color='red')
                    self.passed_label.pack(side='top', pady=100)
                    self.content_frame.configure(fg_color='#dbdbdb', border_color='dbdbdb')
                    self.variant_label.configure(bg_color='#dbdbdb')
                    self.passed_flag = True
                    if self.server_flag:
                        try:
                            self.request_data = {
                                "name": self.fio,
                                "result": 'СПИСАЛ',
                                "questions": '',
                                "variant": self.variant_file,
                                "time": f'{datetime.datetime.now().strftime('%H:%M | %d.%m.%Y')}'
                            }
                            response = requests.post(f"{self.ip}/api/data", json=self.request_data)
                            if response.json()['status'] == 'success':
                                pass
                            elif response['status'] == 'error':
                                messagebox.showerror(title='Ошибка', message=f'Ошибка {response['error']}. Результаты не отправлены на сервер')
                        except Exception as e:
                            messagebox.showerror(title='Ошибка', message=f'Ошибка отправки данных на сервер: {e}')
    
        self.exit_button.configure(state=ctk.DISABLED)
        self.exit_button.place(relx=0.46, rely=0.75)
        self.practice_button = ctk.CTkButton(self, text='Перейти к практике', command=lambda: self.practice())
        self.practice_button.place(relx=0.46, rely=0.8)
        time.sleep(3)
        self.exit_button.configure(state=ctk.ACTIVE)

    def practice(self):
        """Функция для практических заданий"""
        # Открываем диалог выбора JSON файла
        file_path = filedialog.askopenfilename(
            title="Выберите файл с заданиями",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        
        if not file_path:
            return
        
        try:
            # Загружаем JSON файл
            with open(file_path, 'r', encoding='utf-8') as f:
                practice_data = json.load(f)
            
            # Проверяем структуру данных
            if 'task_type' not in practice_data:
                messagebox.showerror("Ошибка", "Неверный формат файла: отсутствует поле 'task_type'")
                return
            
            # Изменяем разрешение экрана на 800x600 и убираем полноэкранный режим
            self.geometry("800x600")
            self.state('normal')  # Убираем полноэкранный режим
            self.overrideredirect(False)  # Восстанавливаем стандартные рамки окна
            self.resizable(True, True)
            
            # Очищаем текущий интерфейс
            for widget in self.winfo_children():
                widget.destroy()
            
            # Создаем интерфейс для практических заданий
            self.create_practice_interface(practice_data)
            
            # Запускаем мониторинг ping в отдельном потоке
            self.ping_monitor = threading.Thread(target=self.monitor_ping, args=(practice_data,), daemon=True)
            self.ping_monitor.start()
            
        except json.JSONDecodeError:
            messagebox.showerror("Ошибка", "Неверный формат JSON файла")
        except Exception as e:
            messagebox.showerror("Ошибка", f"Ошибка при загрузке файла: {str(e)}")

    def create_practice_interface(self, practice_data):
        """Создает интерфейс для отображения практических заданий"""
        # Основной контейнер
        self.practice_container = ctk.CTkScrollableFrame(self)
        self.practice_container.pack(fill="both", expand=True, padx=10, pady=10)
        
        # Заголовок
        header_frame = ctk.CTkFrame(self.practice_container)
        header_frame.pack(fill="x", pady=(0, 20))
        
        ctk.CTkLabel(
            header_frame,
            text="Практические задания",
            font=('Arial', 24, 'bold')
        ).pack(pady=5)
        
        ctk.CTkLabel(
            header_frame,
            text=f"Студент: {self.fio}",
            font=('Arial', 16)
        ).pack(pady=2)
        
        ctk.CTkLabel(
            header_frame,
            text=f"Тип: {practice_data['task_type']}",
            font=('Arial', 14),
            text_color="gray"
        ).pack(pady=2)
        
        # Кнопка выхода
        exit_button = ctk.CTkButton(
            self,
            text="Выход",
            command=sys.exit,
            width=100
        )
        exit_button.place(relx=0.02, rely=0.02)
        
        # Ищем все задания (task1, task2, ...)
        task_keys = [key for key in practice_data.keys() if key.startswith('task') and key[4:].isdigit()]
        task_keys.sort(key=lambda x: int(x[4:]))
        
        if not task_keys:
            ctk.CTkLabel(
                self.practice_container,
                text="Нет заданий в файле",
                font=('Arial', 16),
                text_color="gray"
            ).pack(pady=50)
            return
        
        # Создаем фрейм для заданий
        tasks_frame = ctk.CTkFrame(self.practice_container)
        tasks_frame.pack(fill="both", expand=True, padx=10)
        
        # Заголовки таблицы
        headers_frame = ctk.CTkFrame(tasks_frame)
        headers_frame.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(headers_frame, text="№", width=40, font=('Arial', 14, 'bold')).grid(row=0, column=0, padx=5)
        ctk.CTkLabel(headers_frame, text="Статус", width=80, font=('Arial', 14, 'bold')).grid(row=0, column=1, padx=5)
        ctk.CTkLabel(headers_frame, text="Задание", width=300, font=('Arial', 14, 'bold')).grid(row=0, column=2, padx=5)
        ctk.CTkLabel(headers_frame, text="Хост", width=150, font=('Arial', 14, 'bold')).grid(row=0, column=3, padx=5)
        ctk.CTkLabel(headers_frame, text="Время", width=100, font=('Arial', 14, 'bold')).grid(row=0, column=4, padx=5)
        
        # Создаем словарь для хранения статусов заданий
        self.task_statuses = {}
        
        # Отображаем каждое задание
        for i, task_key in enumerate(task_keys, 1):
            task_data = practice_data[task_key]
            
            if isinstance(task_data, list) and len(task_data) >= 1:
                task_name = task_data[0]
                host_ip = task_data[1]
                task_time = datetime.datetime.now().strftime('%H:%M:%S')
                
                # Создаем строку для задания
                task_row = ctk.CTkFrame(tasks_frame)
                task_row.pack(fill="x", pady=8, padx=5)
                
                # Номер задания
                ctk.CTkLabel(task_row, text=str(i), width=40, font=('Arial', 14)).grid(row=0, column=0, padx=5)
                
                # Индикатор статуса (изначально красный)
                status_frame = ctk.CTkFrame(task_row, width=50, height=30)
                status_frame.grid(row=0, column=1, padx=5)
                status_frame.grid_propagate(False)
                
                # Создаем круглый индикатор
                status_canvas = ctk.CTkCanvas(status_frame, width=30, height=30, bg="#2b2b2b", highlightthickness=0)
                status_canvas.place(relx=0.5, rely=0.5, anchor="center")
                status_circle = status_canvas.create_oval(5, 5, 25, 25, fill="red", outline="")
                
                # Сохраняем ссылки на элементы для обновления
                self.task_statuses[task_key] = {
                    'row': task_row,
                    'canvas': status_canvas,
                    'circle': status_circle,
                    'host': host_ip,
                    'last_status': False, 
                    'time_label': None  
                }
                
                # Название задания
                ctk.CTkLabel(task_row, text=task_name, width=300, anchor="w", font=('Arial', 14)).grid(row=0, column=2, padx=5, sticky="w")
                
                # IP-адрес хоста
                ctk.CTkLabel(task_row, text=host_ip, width=150, font=('Arial', 12), text_color="lightblue").grid(row=0, column=3, padx=5)
                
                # Время выполнения
                time_label = ctk.CTkLabel(task_row, text=task_time, width=100, font=('Arial', 14))
                time_label.grid(row=0, column=4, padx=5)
                
                # Сохраняем ссылку на метку времени
                self.task_statuses[task_key]['time_label'] = time_label

    def monitor_ping(self, practice_data):
        """Мониторинг доступности хостов через ping"""
        import subprocess
        import platform
        
        # Функция проверки ping
        def ping_host(host):
            try:
                # Параметры ping в зависимости от ОС
                param = '-n' if platform.system().lower() == 'windows' else '-c'
                command = ['ping', param, '2', host]
                
                # Выполняем ping с таймаутом
                result = subprocess.run(command, 
                                    stdout=subprocess.PIPE, 
                                    stderr=subprocess.PIPE,
                                    timeout=5)
                
                return result.returncode == 0
            except:
                return False
        
        # Бесконечный цикл мониторинга
        while True:
            try:
                for task_key, task_info in self.task_statuses.items():
                    host = task_info['host']
                    
                    # Проверяем доступность хоста
                    is_alive = ping_host(host)
                    
                    # Обновляем цвет индикатора
                    color = "green" if is_alive else "red"
                    
                    # Обновляем UI в основном потоке
                    self.after(0, self.update_task_status, task_key, color, is_alive)
                
                # Пауза между проверками (5 секунд)
                time.sleep(5)
            
            except Exception as e:
                print(f"Ошибка в мониторинге ping: {e}")
                time.sleep(5)
            try:
                # Собираем данные о заданиях
                result_data = {
                    'name': self.fio,
                    'practice_flag': True,
                    'task_type': practice_data['task_type']
                }
                
                # Добавляем статусы заданий
                for task_key, task_info in self.task_statuses.items():
                    if task_key in practice_data:
                        task_data = practice_data[task_key]
                        if isinstance(task_data, list) and len(task_data) >= 2:
                            # Берем исходное имя задания
                            task_name = task_data[0]
                            # Текущий статус
                            task_status = task_info['last_status']
                            # Время выполнения (либо исходное, либо обновленное)
                            task_time = task_info['time_label'].cget("text")
                            # Сохраняем в результат
                            result_data[task_key] = [task_name, task_status, task_time]
                
                # Отправляем на сервер
                if self.server_flag:
                    response = requests.post(f"{self.ip}/api/data", json=result_data)
                    if response.status_code == 200:
                        response_data = response.json()
                else:
                    # Сохраняем локально если сервер недоступен
                    filename = f"practice_{self.fio}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                    with open(filename, 'w', encoding='utf-8') as f:
                        json.dump(result_data, f, ensure_ascii=False, indent=2)
            
            except Exception as e:
                messagebox.showerror("Ошибка", f"Ошибка при отправке результатов: {str(e)}")

    def update_task_status(self, task_key, color, status):
        """Обновляет статус задания в UI"""
        if task_key in self.task_statuses:
            task_info = self.task_statuses[task_key]
            
            # Обновляем цвет круга
            task_info['canvas'].itemconfig(task_info['circle'], fill=color)
            
            # Обновляем время, если статус изменился на "доступен"
            if status and not task_info['last_status']:
                current_time = datetime.datetime.now().strftime('%H:%M:%S')
                task_info['time_label'].configure(text=current_time)
            
            # Сохраняем текущий статус
            task_info['last_status'] = status

    
    def on_scroll(self, *args):
        self.canvas.xview(*args)

    def on_frame_configure(self, event):
        self.canvas.configure(scrollregion=self.canvas.bbox('all'))

    def generate_key(self, key):
        key_bytes = key.encode('utf-8')
        return hashlib.sha256(key_bytes).digest()
    
    def decryption_func(self, key_str, encrypted_data):
        decrypted_dict = {}
        attribute_list = ['question', 'answers', 'correct']
        key = self.generate_key(key_str)
        iv = key[:16]
        key = key[16:]

        for attribute in attribute_list:
            encrypted_bytes = base64.b64decode(encrypted_data[attribute])
            aes_cipher = Cipher(algorithms.AES(key), modes.CBC(iv), backend=default_backend()).decryptor()
            unpadded_data = aes_cipher.update(encrypted_bytes) + aes_cipher.finalize()
            unpadder = padding.PKCS7(128).unpadder()
            unpadded_data = unpadder.update(unpadded_data) + unpadder.finalize()
            if attribute == 'answers' or attribute == 'correct':
                decrypted_dict[attribute] = ast.literal_eval(unpadded_data.decode('utf-8'))
            else:
                decrypted_dict[attribute] = unpadded_data.decode('utf-8')
    
        return decrypted_dict
    
    def decrypt_time(self, key_str, encrypted_data):
        key = self.generate_key(key_str)
        iv = key[:16]
        key = key[16:]
        aes_cipher = Cipher(algorithms.AES(key), modes.CBC(iv), backend=default_backend()).decryptor()

        encrypted_bytes = base64.b64decode(encrypted_data.encode('utf-8'))
        decrypted = aes_cipher.update(encrypted_bytes) + aes_cipher.finalize()

        unpadder = padding.PKCS7(128).unpadder()
        unpadded_data = unpadder.update(decrypted) + unpadder.finalize()

        return unpadded_data.decode('utf-8')
    
    def load_test(self):
        try:
            file = filedialog.askopenfilename(filetypes=[("JSON files", "*.json")])
            if not file:
                raise RuntimeError
            self.variant_file = os.path.basename(file)
            self.variant_label = ctk.CTkLabel(master=self, text=self.variant_file, font=('Arial', 42, 'bold'))
            self.variant_label.place(relx=0.85, rely=0.9)
            with open(file, 'r', encoding='utf-8') as f:
                data = json.load(f)

                for question in data:
                    question['question']
                    question['answers']
                    question['correct']
                    question['image']
                    question['id']
                    question['question_type']

                self.questions = data
                key = self.questions[-1]['password']
                password = ctk.CTkInputDialog(title='Авторизация', text='Введите пароль').get_input()

                if check_password_hash(str(key), str(password)):
                    counter = 0
                    for question in self.questions:
                        update = self.decryption_func(str(password), question)
                        self.questions[counter].update(update)
                        counter += 1

                    self.time = int(self.decrypt_time(key_str=password, encrypted_data=self.questions[-1]['time']))
                    
                    if not str(self.time).isnumeric():
                        raise KeyError
                    
                    self.create_questions(len(self.questions))
                    self.load_button.destroy()
                    self.s_practice_button.destroy()
                    self.exit_button.place_forget()
                    self.bad_guy_check.start()
                    self.timer.start()
                    try:
                        self.request_data = {
                            "name": self.fio,
                            "variant": self.variant_file,
                            "time": f'{datetime.datetime.now().strftime('%H:%M | %d.%m.%Y')}'
                        }
                        response = requests.post(f"{self.ip}/api/data", json=self.request_data)
                        if response.json()['status'] == 'success':
                            pass
                        elif response['status'] == 'error':
                            messagebox.showerror(title='Ошибка', message=f'Ошибка {response['error']}. Данные не отправлены на сервер')
                    except Exception as e:
                        messagebox.showerror(title='Ошибка', message=f'Ошибка отправки данных на сервер: {e}')
                else:
                    messagebox.showerror(title='Ошибка авторизации', message='Неверный пароль')
                    raise RuntimeError

        except KeyError as e:
            messagebox.showerror(title='Файл повреждён', message=f'Не найден ключ: {e}')
        except RuntimeError:
            pass
        except Exception as e:
            messagebox.showerror(title='Файл повреждён', message=f'{e}')

    def create_questions(self, n):
        for i in range(n):
            button = ctk.CTkButton(master=self.tab_frame, text=f"Вопрос {i+1}", command=lambda i=i: self.update_content(i+1))
            button.pack(side='left', padx=5, pady=5)
            self.tab_buttons.append(button)

    def create_widgets(self, id):
        self.textbox_question = ctk.CTkTextbox(master=self.content_frame, width=self.width * 0.5729)
        self.textbox_question.place(relx=0.2, rely=0.065)
        self.textbox_question.insert('0.0', str(self.questions[id-1]['question']))
        self.textbox_question.configure(state=ctk.DISABLED)
        self.image_label = ctk.CTkLabel(master=self.content_frame, text='')

        if self.questions[id-1]['question_type'] == 'Checkboxes':
            for i in range(len(self.questions[id-1]['answers'])):
                var = ctk.BooleanVar()
                answer_checkbox = ctk.CTkCheckBox(master=self.content_frame, text='', variable=var)
                answer_checkbox.place(rely=0.4 + i * 0.03, relx=0.27)
                self.checkboxes.append(answer_checkbox)

                answer_entry = ctk.CTkEntry(master=self.content_frame, width=self.width * 0.4427)
                answer_entry.place(rely=0.4 + i * 0.03, relx=0.29)
                answer_entry.insert(ctk.END, str(self.questions[id-1]['answers'][i]))
                answer_entry.configure(state=ctk.DISABLED)
                self.entries.append(answer_entry)

        elif self.questions[id-1]['question_type'] == 'String':
            answer_entry = ctk.CTkEntry(master=self.content_frame, width=self.width * 0.4427)
            answer_entry.place(rely=0.4, relx=0.29)
            self.entries.append(answer_entry)
        
        elif self.questions[id-1]['question_type'] == 'PictureString':
            answer_entry = ctk.CTkEntry(master=self.content_frame, width=self.width * 0.4427)
            answer_entry.place(rely=0.5, relx=0.29)

            self.entries.append(answer_entry)
            self.textbox_question.configure(width=self.width * 0.234375)

            image_data = base64.b64decode(self.questions[id-1]['image'])
            image = Image.open(BytesIO(image_data))
            image_for_widget = ctk.CTkImage(dark_image=image, size=(self.width * 0.3125, self.height * 0.37))
            self.image_label.place(relx=0.45, rely=0.065)
            self.image_label.configure(image=image_for_widget)

        elif self.questions[id-1]['question_type'] == 'PictureCheckboxes':
            for i in range(len(self.questions[id-1]['answers'])):
                var = ctk.BooleanVar()
                answer_checkbox = ctk.CTkCheckBox(master=self.content_frame, text='', variable=var)
                answer_checkbox.place(rely=0.4 + i * 0.03, relx=0.27)
                self.checkboxes.append(answer_checkbox)

                answer_entry = ctk.CTkEntry(master=self.content_frame, width=self.width * 0.4427)
                answer_entry.place(rely=0.4 + i * 0.03, relx=0.29)
                answer_entry.insert(ctk.END, str(self.questions[id-1]['answers'][i]))
                answer_entry.configure(state=ctk.DISABLED)
                self.entries.append(answer_entry)

            self.textbox_question.configure(width=self.width * 0.234375)
            image_data = base64.b64decode(self.questions[id-1]['image'])
            image = Image.open(BytesIO(image_data))
            image_for_widget = ctk.CTkImage(dark_image=image, size=(self.width * 0.3125, self.height * 0.3))
            self.image_label.place(relx=0.45, rely=0.065)
            self.image_label.configure(image=image_for_widget)


        self.button_answer = ctk.CTkButton(master=self.content_frame, text='Ответить', command=self.answer)
        self.button_answer.place(relx=0.7, rely=0.8)

        self.bind('<KeyPress>', self.bind_function)

    def bind_function(self, event):
        if event.keysym == 'Return':
            self.answer()
    
    def update_content(self, tab_index):
        for widget in self.content_frame.winfo_children():
            widget.destroy()

        self.checkboxes.clear()
        self.entries.clear()

        self.current_question = tab_index
        self.create_widgets(self.questions[tab_index-1]['id'])

    def answer(self):
            current_question = self.questions[self.current_question - 1]
            approved = True
            if current_question['question_type'] == 'Checkboxes' or current_question['question_type'] == 'PictureCheckboxes':
                for i, entry in enumerate(self.entries):
                    if self.checkboxes[i].get():
                        if entry.get() not in current_question['correct']:
                            approved = False
                        else:
                            self.correct_counter += 1
                if self.correct_counter != len(current_question['correct']):
                    approved = False

                self.correct_counter = 0
                self.questions_counter += 1
                if approved:
                    self.score += 1
            elif current_question['question_type'] == 'String' or current_question['question_type'] == 'PictureString':  
                if self.entries[0].get() not in current_question['answers']:
                    approved = False
                
                if approved:
                    self.score += 1

                self.questions_counter += 1

            if self.questions_counter == len(self.questions):
                for widget in self.tab_frame.winfo_children():
                    widget.destroy()

                for widget in self.content_frame.winfo_children():
                    widget.destroy()

                self.passed_flag = True
                self.passed_fio = ctk.CTkLabel(master=self.content_frame, text=self.fio, font=('Arial', 52, 'bold'))
                self.passed_fio.pack(side='top', pady=100)

                self.passed_label = ctk.CTkLabel(master=self.content_frame, text=f'Результат: {self.score} из {len(self.questions)}', font=('Arial', 82, 'bold'))
                self.passed_label.pack(side='top', pady=100)

                self.passed_time = ctk.CTkLabel(master=self.content_frame, text=f'{datetime.datetime.now().strftime('%H:%M | %d.%m.%Y')}', font=('Arial', 52, 'bold'))
                self.passed_time.pack(side='top', pady=100)


                if self.server_flag:
                    try:
                        self.request_data = {
                            "name": self.fio,
                            "result": self.score,
                            "questions": len(self.questions),
                            "variant": self.variant_file,
                            "time": f'{datetime.datetime.now().strftime('%H:%M | %d.%m.%Y')}'
                        }
                        response = requests.post(f"{self.ip}/api/data", json=self.request_data)
                        if response.json()['status'] == 'success':
                            pass
                        elif response['status'] == 'error':
                            messagebox.showerror(title='Ошибка', message=f'Ошибка {response['error']}. Результаты не отправлены на сервер')
                    except Exception as e:
                        messagebox.showerror(title='Ошибка', message=f'Ошибка отправки данных на сервер: {e}')

            else:
                self.tab_buttons[self.current_question - 1].configure(state=ctk.DISABLED)
                self.answered_label = ctk.CTkLabel(master=self.content_frame, text='Ответ записан', font=('Arial', 32, 'bold'), text_color='green')
                self.answered_label.place(relx=0.7, rely=0.85)
                self.button_answer.configure(state=ctk.DISABLED)

                for checkbox in self.checkboxes:
                    checkbox.configure(state=ctk.DISABLED)

if __name__ == '__main__':
    app = TestPlayer()
    def on_closing():
        if messagebox.askokcancel("Выход", "Вы действительно хотите выйти?"):
            app.destroy()
    app.protocol("WM_DELETE_WINDOW", on_closing)
    app.mainloop()