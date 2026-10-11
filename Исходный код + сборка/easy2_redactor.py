import customtkinter as ctk
import json
import re
from tkinter import filedialog, messagebox
from werkzeug.security import generate_password_hash, check_password_hash
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.backends import default_backend
import base64
import hashlib
import ast
import time
import os
import threading
import sys
from PIL import Image
from io import BytesIO
import tkinter as tk
#Типы: Checkboxes, String, PictureCheckboxes, PictureString

class Redactor(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.textbox_question = None
        ctk.set_appearance_mode("dark")
        
        self.title('Easy2-redactor')
        self.state('zoomed')
        #self.overrideredirect(True)
        self.geometry("960x960")
        self.resizable(width=False, height=False)

        self.id = 1
        self.current_question = 1
        self.answer_checkboxes = []
        self.answer_entries = []
        self.questions = []
        self.image_base64 = 0
        self.current_type = 'Checkboxes'
        self.type_var = ctk.StringVar(value='Выбор ответов')

        self.canvas = ctk.CTkCanvas(self, height=32)
        self.canvas.config(bg='#2b2b2b', highlightbackground='#2b2b2b')
        self.canvas.pack(side='top', fill='x')

        self.tab_frame = ctk.CTkFrame(self.canvas)
        
        self.canvas.create_window((0, 0), window=self.tab_frame, anchor='nw')

        self.scrollbar = ctk.CTkScrollbar(self, orientation='horizontal', command=self.on_scroll)
        self.scrollbar.pack(side='top', fill='x')

        self.canvas.configure(xscrollcommand=self.scrollbar.set)

        self.tab_frame.bind('<Configure>', self.on_frame_configure)

        self.add_tabs()

        self.content_frame = ctk.CTkFrame(self)
        self.content_frame.pack(side='top', fill='both', expand=True)

        self.create_question_widgets()
        self.create_answers()
        
        self.reserve_copy_loading()

    def generate_key(self, key):
        key_bytes = key.encode('utf-8')
        return hashlib.sha256(key_bytes).digest()
    
    def encryption_func(self, key_str, data):
        encrypted_dict = {}
        attribute_list = ['question', 'answers', 'correct']
        key = self.generate_key(key_str)
        iv = key[:16]
        key = key[16:]
        for i in range(3):
            aes_cipher = Cipher(algorithms.AES(key), modes.CBC(iv), backend=default_backend()).encryptor()
            data_bytes = str(data[attribute_list[i]]).encode('utf-8')
            padder = padding.PKCS7(128).padder()
            padded_data = padder.update(data_bytes) + padder.finalize()
            encrypted = aes_cipher.update(padded_data) + aes_cipher.finalize()
            encrypted_dict.update({attribute_list[i]: base64.b64encode(encrypted).decode('utf-8')})
        return encrypted_dict
    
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
    
    def encrypt_time(self, key, data):
        key = self.generate_key(key)
        iv = key[:16]
        key = key[16:]
        aes_cipher = Cipher(algorithms.AES(key), modes.CBC(iv), backend=default_backend()).encryptor()

        data_bytes = data.encode('utf-8')
        padder = padding.PKCS7(128).padder()
        padded_data = padder.update(data_bytes) + padder.finalize()
        encrypted = aes_cipher.update(padded_data) + aes_cipher.finalize()

        return base64.b64encode(encrypted).decode('utf-8')
    
    def add_tabs(self, n=None):
        if n:
            for i in range(n-1):
                button = ctk.CTkButton(master=self.tab_frame, text=f"Вопрос {i+2}", command=lambda i=i:self.update_content(i+2))
                button.pack(side='left', padx=5, pady=5)
        else:
            button = ctk.CTkButton(master=self.tab_frame, text=f"Вопрос {self.id}", 
                                   command=lambda:self.update_content(int(re.findall(r'\b\d+\b', button.cget('text'))[0])))
            button.pack(side='left', padx=5, pady=5)

    def on_scroll(self, *args):
        self.canvas.xview(*args)

    def on_frame_configure(self, event):
        self.canvas.configure(scrollregion=self.canvas.bbox('all'))

    def cleanup_widgets(self):
        """Очистка всех виджетов вопроса"""
        widgets_to_clean = [
            'label_question', 'textbox_question', 'question_save_button',
            'update_button', 'delete_button', 'record_test_button',
            'open_button', 'change_type_button', 'picture_button',
            'picture_show_label', 'picture_label', 'number_button',
            'label_success_record', 'label_success_edit'
        ]

        for widget_name in widgets_to_clean:
            if hasattr(self, widget_name) and getattr(self, widget_name) is not None:
                try:
                    widget = getattr(self, widget_name)
                    if hasattr(widget, 'destroy'):
                        widget.destroy()
                except:
                    pass
                setattr(self, widget_name, None)

        # Очистка контекстного меню
        if hasattr(self, 'context_menu') and self.context_menu is not None:
            try:
                self.context_menu.destroy()
            except:
                pass
            self.context_menu = None

    def forget_widgets(self, forgotten):
        for i in forgotten:
            i.destroy()
        forgotten.clear()

    def create_answers(self, n=4, index=None, question_type='Checkboxes'):
        self.answer_checkboxes.clear()
        self.answer_entries.clear()
        if question_type == 'Checkboxes':
            try:
                if self.questions[index]:
                    for i in range(n):
                        var = ctk.BooleanVar()
                        answer_checkbox = ctk.CTkCheckBox(master=self.content_frame, text='', variable=var)
                        answer_checkbox.place(rely=0.4 + i * 0.03, relx=0.24)

                        answer_entry = ctk.CTkEntry(master=self.content_frame, width=450)
                        answer_entry.place(rely=0.4 + i * 0.03, relx=0.28)

                        if self.questions[index]['question_type'] == 'Checkboxes':
                            answer_entry.insert(ctk.END, str(self.questions[index]['answers'][i]))
                        
                        if self.questions[index]['answers'][i] in self.questions[index]['correct']:
                            answer_checkbox.select()

                        self.answer_checkboxes.append(answer_checkbox)
                        self.answer_entries.append(answer_entry)
                        self.number_button.configure(text=f'Кол-во ответов: {n}')

            except TypeError:
                for i in range(n):
                    var = ctk.BooleanVar()
                    answer_checkbox = ctk.CTkCheckBox(master=self.content_frame, text='', variable = var)
                    answer_checkbox.place(rely=0.4 + i * 0.03, relx=0.24)

                    answer_entry = ctk.CTkEntry(master=self.content_frame, width=450)
                    answer_entry.place(rely=0.4 + i * 0.03, relx=0.28)

                    self.answer_checkboxes.append(answer_checkbox)
                    self.answer_entries.append(answer_entry)

        elif question_type == 'String':
            try:
                if self.questions[index]:
                        answer_entry = ctk.CTkEntry(master=self.content_frame, width=450)
                        answer_entry.place(rely=0.4, relx=0.28)

                        if self.questions[index]['question_type'] == 'String':
                            answer_entry.insert(ctk.END, ', '.join(self.questions[index]['answers']))
                            
                        self.answer_entries.append(answer_entry)
                        self.number_button.place_forget()
                        self.label_question.configure(text='Введите допустимые ответы через запятую')
                        
            except TypeError:
                answer_entry = ctk.CTkEntry(master=self.content_frame, width=450)
                answer_entry.place(rely=0.4, relx=0.28)
                self.answer_entries.append(answer_entry)
                self.number_button.place_forget()
                self.label_question.configure(text='Введите допустимые ответы через запятую')
            
        elif question_type == 'PictureString':
            try:
                if self.questions[index]:
                        answer_entry = ctk.CTkEntry(master=self.content_frame, width=450)
                        answer_entry.place(rely=0.4, relx=0.28)

                        if self.questions[index]['question_type'] == 'PictureString':
                            answer_entry.insert(ctk.END, ', '.join(self.questions[index]['answers']))

                        self.textbox_question.pack_configure(anchor='w')
                        self.textbox_question.configure(width=450)

                        self.answer_entries.append(answer_entry)
                        self.number_button.place_forget()

                        self.picture_button.place(relx=0.03, rely=0.4)
                        self.picture_show_label.place(relx=0.6, rely=0.15)
                        self.picture_label.place(relx=0.03, rely=0.9)

                        self.label_question.configure(text='Введите допустимые ответы через запятую')
                        
                        if self.questions[index]['image']:
                            image_data = base64.b64decode(self.questions[index]['image'])
                            image = Image.open(BytesIO(image_data))
                            image_for_widget = ctk.CTkImage(dark_image=image, size=(400, 200))

                            self.picture_show_label.place_configure(relx=0.5, rely=0.065)
                            self.picture_show_label.configure(text='', image=image_for_widget)
                            self.picture_label.configure(text='Изображение загружено')            
            except TypeError:
                answer_entry = ctk.CTkEntry(master=self.content_frame, width=450)
                answer_entry.place(rely=0.4, relx=0.28)
                self.answer_entries.append(answer_entry)
                self.number_button.place_forget()

                self.textbox_question.pack_configure(anchor='w')
                self.textbox_question.configure(width=450)

                self.picture_show_label.place(relx=0.6, rely=0.15)
                self.picture_button.place(relx=0.03, rely=0.4)
                self.picture_label.place(relx=0.03, rely=0.9)
                self.label_question.configure(text='Введите допустимые ответы через запятую')
                
        elif question_type == 'PictureCheckboxes':
            try:
                if self.questions[index]:
                    for i in range(n):
                        var = ctk.BooleanVar()
                        answer_checkbox = ctk.CTkCheckBox(master=self.content_frame, text='', variable=var)
                        answer_checkbox.place(rely=0.4 + i * 0.03, relx=0.24)

                        answer_entry = ctk.CTkEntry(master=self.content_frame, width=450)
                        answer_entry.place(rely=0.4 + i * 0.03, relx=0.28)

                        if self.questions[index]['question_type'] == 'PictureCheckboxes':
                            answer_entry.insert(ctk.END, str(self.questions[index]['answers'][i]))
                        
                        if self.questions[index]['answers'][i] in self.questions[index]['correct']:
                            answer_checkbox.select()

                        self.answer_checkboxes.append(answer_checkbox)
                        self.answer_entries.append(answer_entry)
                        self.number_button.configure(text=f'Кол-во ответов: {n}')

                        self.textbox_question.pack_configure(anchor='w')
                        self.textbox_question.configure(width=450)

                        self.picture_button.place(relx=0.03, rely=0.35)
                        self.picture_show_label.place(relx=0.6, rely=0.15)
                        self.picture_label.place(relx=0.03, rely=0.9)

                        self.label_question.configure(text='Введите допустимые ответы через запятую')
                        
                        if self.questions[index]['image']:
                            image_data = base64.b64decode(self.questions[index]['image'])
                            image = Image.open(BytesIO(image_data))
                            image_for_widget = ctk.CTkImage(dark_image=image, size=(400, 200))

                            self.picture_show_label.place_configure(relx=0.5, rely=0.065)
                            self.picture_show_label.configure(text='', image=image_for_widget)
                            self.picture_label.configure(text='Изображение загружено')            
            except TypeError:
                for i in range(n):
                    var = ctk.BooleanVar()
                    answer_checkbox = ctk.CTkCheckBox(master=self.content_frame, text='', variable = var)
                    answer_checkbox.place(rely=0.4 + i * 0.03, relx=0.24)

                    answer_entry = ctk.CTkEntry(master=self.content_frame, width=450)
                    answer_entry.place(rely=0.4 + i * 0.03, relx=0.28)

                    self.answer_checkboxes.append(answer_checkbox)
                    self.answer_entries.append(answer_entry)

                self.textbox_question.pack_configure(anchor='w')
                self.textbox_question.configure(width=450)

                self.picture_show_label.place(relx=0.6, rely=0.15)
                self.picture_button.place(relx=0.03, rely=0.35)
                self.picture_label.place(relx=0.03, rely=0.9)
                self.label_question.configure(text='Введите допустимые ответы через запятую')

    def show_context_menu(self, event):
        """Показать контекстное меню"""
        try:
            self.context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.context_menu.grab_release()

    def setup_universal_context_menu(self):
        """Настройка универсального контекстного меню для всех текстовых виджетов"""
        # Создаем меню один раз
        if not hasattr(self, 'context_menu') or self.context_menu is None:
            self.context_menu = tk.Menu(self, tearoff=0, bg="#2b2b2b", fg="white")
            self.context_menu.add_command(label="Вставить",
                                          command=lambda: self.paste_from_clipboard(None))
            self.context_menu.add_command(label="Копировать",
                                          command=lambda: self.copy_to_clipboard(None))
            self.context_menu.add_command(label="Вырезать",
                                          command=lambda: self.cut_to_clipboard(None))

        # Привязываем к основному окну и делегируем обработку
        self.bind('<Button-3>', self.on_right_click)

    def on_right_click(self, event):
        """Обработчик правого клика для определения виджета"""
        # Определяем виджет под курсором
        widget = event.widget

        # Проверяем тип виджета
        if isinstance(widget, (ctk.CTkTextbox, ctk.CTkEntry)):
            # Устанавливаем фокус на виджет
            widget.focus_set()

            # Показываем контекстное меню
            try:
                self.context_menu.tk_popup(event.x_root, event.y_root)
            finally:
                self.context_menu.grab_release()

        return "break"  # Предотвращаем всплытие события

    def copy_to_clipboard(self, event=None):
        """Копировать текст в буфер обмена"""
        widget = self.focus_get()
        if isinstance(widget, (ctk.CTkTextbox, ctk.CTkEntry)):
            try:
                if hasattr(widget, 'get'):
                    text = widget.get()
                    self.clipboard_clear()
                    self.clipboard_append(text)
            except:
                pass

    def cut_to_clipboard(self, event=None):
        """Вырезать текст в буфер обмена"""
        widget = self.focus_get()
        if isinstance(widget, (ctk.CTkTextbox, ctk.CTkEntry)):
            try:
                if hasattr(widget, 'get'):
                    text = widget.get()
                    self.clipboard_clear()
                    self.clipboard_append(text)
                    widget.delete(0, 'end')
            except:
                pass

    def paste_from_clipboard(self, event=None):
        """Вставить текст из буфера обмена в текущий активный виджет"""
        try:
            # Получаем текст из буфера обмена
            try:
                text = self.clipboard_get()
                if not text or text.isspace():
                    return 'break' if event else None
            except tk.TclError:
                return 'break' if event else None

            # Определяем виджет с фокусом
            widget = self.focus_get()

            # Если виджет не текстовый, ищем под курсором
            if not widget or not isinstance(widget, (ctk.CTkTextbox, ctk.CTkEntry)):
                # Попробуем найти виджет под курсором мыши
                try:
                    x, y = self.winfo_pointerxy()
                    widget = self.winfo_containing(x, y)
                except:
                    pass

            # Если всё ещё нет подходящего виджета, используем textbox_question
            if not widget or not isinstance(widget, (ctk.CTkTextbox, ctk.CTkEntry)):
                if hasattr(self, 'textbox_question') and self.textbox_question:
                    widget = self.textbox_question
                    widget.focus_set()

            if not widget or not isinstance(widget, (ctk.CTkTextbox, ctk.CTkEntry)):
                return 'break' if event else None

            # Вставляем текст в зависимости от типа виджета
            try:
                if isinstance(widget, ctk.CTkTextbox):
                    # Для многострочного текста
                    widget.insert('insert', text)
                elif isinstance(widget, ctk.CTkEntry):
                    # Для однострочного ввода
                    # Проверяем, есть ли выделенный текст
                    try:
                        if widget.selection_present():
                            # Удаляем выделенный текст перед вставкой
                            widget.delete('sel.first', 'sel.last')
                    except:
                        pass
                    widget.insert('insert', text)

                # Возвращаем фокус виджету
                widget.focus_set()

            except Exception as e:
                print(f"Ошибка вставки в виджет: {e}")

            # Предотвращаем стандартное поведение для событий
            if event:
                return 'break'

        except Exception as e:
            print(f"Общая ошибка вставки: {e}")
            if event:
                return 'break'

        return None

    def create_question_widgets(self, change_flag=False):
        self.cleanup_widgets()
        self.label_question1 = ctk.CTkLabel(master=self.content_frame, text='Введите вопрос', font=('Arial', 20, 'bold'))
        self.label_question1.pack(side='top', pady=10)

        self.textbox_question = ctk.CTkTextbox(master=self.content_frame, width=900)
        self.textbox_question.pack(side='top', padx=20, pady=10)
        self.textbox_question.bind('<Control-v>', lambda event: self.paste_from_clipboard(event))
        self.textbox_question.bind('<Control-V>', lambda event: self.paste_from_clipboard(event))

        if not hasattr(self, 'context_menu') or self.context_menu is None:
            self.context_menu = tk.Menu(self, tearoff=0, bg="#2b2b2b", fg="white")
            self.context_menu.add_command(label="Вставить",
                                          command=lambda: self.paste_from_clipboard(None))

        self.textbox_question.bind('<Button-3>', lambda e: self.context_menu.tk_popup(e.x_root, e.y_root))

        self.label_question = ctk.CTkLabel(master=self.content_frame, text='Введите ответы', font=('Arial', 20, 'bold'))
        self.label_question.pack(side='top', pady=40)

        self.question_save_button = ctk.CTkButton(master=self.content_frame, text='Записать вопрос', command=self.record_question)
        self.update_button = ctk.CTkButton(master=self.content_frame, text='Сохранить изменения', 
                                           command=lambda:self.update_question(self.current_question))
        self.delete_button = ctk.CTkButton(master=self.content_frame, text='Удалить вопрос', command=self.delete_answer)

        if not change_flag:
            self.question_save_button.place(relx=0.3, rely=0.8)
        else:
            self.update_button.place(relx=0.4, rely=0.8)
            self.delete_button.place(relx=0.2, rely=0.8)

        self.record_test_button = ctk.CTkButton(master=self.content_frame, text='Сохранить тест', command=self.save_test)
        self.record_test_button.place(relx=0.6, rely=0.8)

        self.open_button = ctk.CTkButton(master=self.content_frame, text='Открыть тест', command=self.open_file)
        self.open_button.place(relx=0.03, rely=0.45)

        self.change_type_button = ctk.CTkOptionMenu(master=self.content_frame, values=['Выбор ответов', 'Краткий ответ', 
                                                                                       'Выбор + фото', 'Краткий ответ + фото'], 
                                                    variable=self.type_var, command=self.change_question_type)
        
        self.change_type_button.place(relx=0.03, rely=0.5)

        self.picture_button = ctk.CTkButton(master=self.content_frame, text='Изображение', command=self.add_image)
        self.picture_show_label = ctk.CTkLabel(master=self.content_frame, text='Выберите изображение', font=('Arial', 14, 'bold'))
        self.picture_label = ctk.CTkLabel(master=self.content_frame, text='Изображение не выбрано', font=('Arial', 14, 'bold'))

        self.number_button = ctk.CTkButton(master=self.content_frame, text='Кол-во ответов: 4', command=self.change_answer_count)
        self.number_button.place(relx=0.03, rely=0.4)

    def change_question_type(self, choice):
        if choice == 'Выбор ответов':
            self.update_content(tab_index=self.current_question, question_type='Checkboxes')
            self.current_type = 'Checkboxes'
        elif choice == 'Краткий ответ':
            self.update_content(tab_index=self.current_question, question_type='String')
            self.current_type = 'String'
        elif choice == 'Краткий ответ + фото':
            self.update_content(self.id, question_type='PictureString')
            self.current_type = 'PictureString'
        elif choice == 'Выбор + фото':
            self.update_content(self.id, question_type='PictureCheckboxes')
            self.current_type = 'PictureCheckboxes'

    def change_answer_count(self):
        self.dialog = ctk.CTkInputDialog(text='Введите кол-во ответов для текущего вопроса (не больше 12)', title='Выберите кол-во ответов')
        n = int(self.dialog.get_input())

        while(n > 12):
            self.dialog = ctk.CTkInputDialog(text='Введите кол-во ответов для текущего вопроса (не больше 12)', title='Выберите кол-во ответов')
            n = int(self.dialog.get_input())

        self.forget_widgets(self.answer_entries)
        self.forget_widgets(self.answer_checkboxes)

        self.answer_checkboxes.clear()
        self.answer_entries.clear()

        self.create_answers(n)
        self.number_button.configure(text=f'Кол-во ответов: {n}')

    def update_content(self, tab_index, question_type=None):
        for widget in self.content_frame.winfo_children():
            widget.destroy()
        self.current_question = tab_index
        self.image_base64 = 0
        try:
            if not question_type:
                question_type = self.questions[tab_index-1]['question_type']
                if question_type == 'Checkboxes':
                    self.current_type = 'Checkboxes'
                    self.type_var.set('Выбор ответов')
                    
                elif question_type == 'String':
                    self.current_type = 'String'
                    self.type_var.set('Краткий ответ')

                elif question_type == 'PictureString':
                    self.current_type = 'PictureString'
                    self.image_base64 = self.questions[tab_index-1]['image']
                    self.type_var.set('Краткий ответ + фото')

                elif question_type == 'PictureCheckboxes':
                    self.current_type = 'PictureCheckboxes'
                    self.image_base64 = self.questions[tab_index-1]['image']
                    self.type_var.set('Выбор + фото')

            self.questions[tab_index-1]['answers']
            self.create_question_widgets(change_flag=True)
            self.create_answers(len(self.questions[tab_index-1]['answers']), tab_index-1, question_type)
            self.textbox_question.insert('0.0', str(self.questions[tab_index-1]['question']))

        except IndexError:
            if not question_type:
                question_type = self.current_type
                if question_type == 'Checkboxes':
                    self.type_var.set('Выбор ответов')
                elif question_type == 'String':
                    self.type_var.set('Краткий ответ')
                elif question_type == 'PictureString':
                    self.type_var.set('Краткий ответ + фото')
                elif question_type == 'PictureCheckboxes':
                    self.type_var.set('Выбор + фото')

            self.create_question_widgets(False)
            self.create_answers(question_type=question_type)

    def add_white_background(self, image):
        original = image
        white_background = Image.new("RGBA", original.size, (255, 255, 255, 255))
        combined_image = Image.alpha_composite(white_background, original).convert("RGB")
        return combined_image

    def add_white_background(self, image):
        if image.mode != 'RGBA':
            if image.mode == 'RGB':
                image = image.convert('RGBA')
            elif image.mode == 'L':  # Градации серого
                image = image.convert('RGBA')
            elif image.mode == 'P':  # Палитра
                image = image.convert('RGBA')
            else:
                # Для других режимов сначала конвертируем в RGB, затем в RGBA
                image = image.convert('RGB').convert('RGBA')

        original = image
        white_background = Image.new("RGBA", original.size, (255, 255, 255, 255))
        combined_image = Image.alpha_composite(white_background, original).convert("RGB")
        return combined_image

    def add_image(self):
        try:
            path = filedialog.askopenfilename(filetypes=[("Изображения", "*.png;*.jpg;*.jpeg;*.gif;*.bmp")])
            if not path:  # Если пользователь отменил выбор
                return

            file_size = os.path.getsize(path)
            if file_size < 3145728:
                image = Image.open(path)

                # Конвертируем в RGBA для изображений с прозрачностью (PNG)
                # и для совместимости с alpha_composite
                if image.mode == 'P' and 'transparency' in image.info:
                    # Для палитровых изображений с прозрачностью
                    image = image.convert('RGBA')
                elif image.mode in ['RGB', 'L']:
                    # Для RGB и grayscale - добавляем альфа-канал
                    image = image.convert('RGBA')
                elif image.mode == 'P':
                    # Для других палитровых изображений
                    image = image.convert('RGBA')

                image = self.add_white_background(image)
                temp_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'temp.jpg')
                image.save(temp_path, "JPEG", quality=95)
                self.picture_show_label.place_configure(relx=0.5, rely=0.065)
                image_for_widget = ctk.CTkImage(dark_image=image, size=(400, 200))
                self.picture_label.configure(text=f'Изображение: {os.path.basename(path)}')
                self.picture_show_label.configure(text='', image=image_for_widget)

                with open(temp_path, "rb") as image_file:
                    self.image_base64 = base64.b64encode(image_file.read()).decode('utf-8')

                os.remove(temp_path)
            else:
                messagebox.showerror(title='Ошибка загрузки', message='Файл должен весить не более 3 Мбайт')
        except FileNotFoundError:
            pass
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось загрузить изображение: {str(e)}")

    def record_question(self):
        question_type = self.current_type
        question_text = self.textbox_question.get('0.0', 'end')
        answers = []
        correct_answers = []

        if question_type == 'Checkboxes' or question_type == 'PictureCheckboxes':
            for i, entry in enumerate(self.answer_entries):
                answers.append(entry.get())
                if self.answer_checkboxes[i].get():
                    correct_answers.append(entry.get())
        elif question_type == 'String' or question_type == 'PictureString':
            answers = self.answer_entries[0].get().split(', ')

        self.questions.append({
            "question": question_text,
            "answers": answers,
            "correct": correct_answers,
            "id": self.id,
            "image": self.image_base64,
            "question_type": question_type
        })
        self.id += 1
        self.add_tabs()
        self.question_save_button.destroy()
        self.update_button.place(relx=0.3, rely=0.8)
        self.delete_button.place(relx=0.03, rely=0.5)
        self.label_success_record = ctk.CTkLabel(master=self.content_frame, text='Вопрос записан в память', font=('Arial', 12, 'bold'), text_color='green')
        self.label_success_record.place(relx=0.3, rely=0.85)

        self.reserve_copy()

    def update_question(self, index):
        question_text = self.textbox_question.get('0.0', 'end')
        current_type = self.current_type
        answers = []
        correct_answers = []
        image_base64 = self.image_base64
        if current_type == 'Checkboxes' or current_type == 'PictureCheckboxes':
            print(self.answer_checkboxes)
            print(self.answer_entries)
            for i, entry in enumerate(self.answer_entries):
                answers.append(entry.get())
                if self.answer_checkboxes[i].get():
                    correct_answers.append(entry.get())
        elif current_type == 'String' or current_type == 'PictureString':
            answers = self.answer_entries[0].get().split(', ')

        self.questions[index-1]= {
            "question": question_text,
            "answers": answers,
            "correct": correct_answers,
            "id": index,
            "image": image_base64,
            "question_type": current_type
        }
        self.label_success_edit = ctk.CTkLabel(master=self.content_frame, text='Изменения сохранены', font=('Arial', 12, 'bold'), text_color='green')
        self.label_success_edit.place(relx=0.4, rely=0.85)

        self.reserve_copy()

    def save_test(self):
        try:
            if not self.questions:
                return

            save_path = filedialog.asksaveasfilename(defaultextension='.json', filetypes=[("JSON files", "*.json")])
            if not save_path:
                raise RuntimeError
            
            self.time_dialog = ctk.CTkInputDialog(title='Сохранение', text='Введите в минутах время на прохождение теста')
            time = self.time_dialog.get_input()

            if time.isnumeric():
                self.time_correct_flag = True
            else:
                self.time_correct_flag = False
                messagebox.showerror(title='Ошибка сохранения', message='Введено некорректное время')
                raise RuntimeError
            
            self.pass_dialog = ctk.CTkInputDialog(title='Сохранение', text='Введите пароль для защиты теста')
            word = self.pass_dialog.get_input()
            if word == '':
                messagebox.showerror(title='Ошибка сохранения', message='Пароль не может быть пустым')
                raise RuntimeError
            elif word is not None:
                self.conf_dialog = ctk.CTkInputDialog(title='Сохранение', text='Подтвердите пароль')
                word_confirm = self.conf_dialog.get_input()
            else:
                raise RuntimeError
            if word != word_confirm:
                messagebox.showerror(title='Ошибка сохранения', message='Пароли не совпадают')
                raise RuntimeError

            password = generate_password_hash(word)
            save_keys = {'password': f'{password}'}
            counter = 0
            for question in self.questions:
                update = self.encryption_func(word, question)
                self.questions[counter].update(update)
                counter += 1

            self.questions[-1].update(save_keys)

            if self.time_correct_flag:
                self.questions[-1].update({'time': self.encrypt_time(word, str(int(time)*60))})

            with open(save_path, 'w', encoding='utf-8') as f:
                json.dump(self.questions, f, ensure_ascii=False, indent=4)
            
            try:
                os.remove(os.path.dirname(os.path.abspath(__file__)) + 'reserve_copy.json')
            except Exception:
                pass

            messagebox.showinfo(title='Сохранение', message=f'Файл сохранён как {save_path}')
        except RuntimeError:
            pass
    
    def open_file(self, reserve_flag=False, file=None):
        try:
            if not reserve_flag:
                file = filedialog.askopenfilename(filetypes=[("JSON files", "*.json")])
                if not file:
                    raise RuntimeError
                with open(file, 'r', encoding='utf-8') as f:
                    self.id = 1
                    self.current_question = 1
                    self.answer_checkboxes = []
                    self.answer_entries = []
                    self.image_base64 = None
                    for widget in self.tab_frame.winfo_children():
                        widget.destroy()
                    self.add_tabs()
                    data = json.load(f)

                    for question in data:
                        question['question']
                        question['answers']
                        question['correct']
                        question['id']
                        question['question_type']

                    self.add_tabs(len(data))
                    self.questions = data

                    key = self.questions[-1]['password']
                    password = ctk.CTkInputDialog(title='Авторизация', text='Введите пароль').get_input()

                    if check_password_hash(str(key), str(password)):
                        counter = 0
                        for question in self.questions:
                                update = self.decryption_func(str(password), question)
                                self.questions[counter].update(update)
                                counter += 1
                    else:
                        messagebox.showerror(title='Ошибка авторизации', message='Неверный пароль')
                        raise RuntimeError
                
            else:
                with open(file, 'r', encoding='utf-8') as f:
                    self.id = 1
                    self.current_question = 1
                    self.answer_checkboxes = []
                    self.answer_entries = []
                    for widget in self.tab_frame.winfo_children():
                        widget.destroy()
                    self.add_tabs()
                    data = json.load(f)

                    for question in data:
                        question['question']
                        question['answers']
                        question['correct']
                        question['id']
                        question['image']
                        question['question_type']

                    self.add_tabs(len(data))
                    self.questions = data
                    print(data)

            self.id = len(data) + 1
            self.add_tabs()
            self.update_content(1)

            messagebox.showinfo(title='Загрузка', message=f'Успешно загружен файл {file}')
        except KeyError as e:
            messagebox.showerror(title='Файл повреждён', message=f'Не найден ключ: {e}')
        except RuntimeError:
            pass
        except Exception as e:
            messagebox.showerror(title='Файл повреждён', message=f'{e}')
    
    def delete_answer(self):
        for widget in self.tab_frame.winfo_children():
            widget.destroy()
        self.id = 1
        for question in self.questions:
            if question['id'] == self.current_question:
                self.questions.pop(self.current_question - 1)
                new_id = 1
                for changed_question in self.questions:
                    changed_question['id'] = new_id
                    new_id += 1
                break
        self.add_tabs()
        self.id = len(self.questions) + 1
        self.add_tabs(self.id)
        self.update_content(self.id)
        self.reserve_copy()

    def get_app_data_dir(self):
        """Получить директорию для данных приложения"""
        if os.name == 'nt':  # Windows
            appdata_dir = os.getenv('APPDATA')
            app_dir = os.path.join(appdata_dir, 'Easy2Redactor')
        else:  # Linux/Mac
            home_dir = os.path.expanduser("~")
            app_dir = os.path.join(home_dir, '.easy2redactor')

        os.makedirs(app_dir, exist_ok=True)
        return app_dir

    def reserve_copy_loading(self):
        try:
            directory = self.get_app_data_dir()
            save_path = os.path.join(directory, 'reserve_copy.json')

            with open(save_path, 'r', encoding='utf-8') as f:
                if json.load(f) != []:
                    if messagebox.askyesno(title='Восстановление', message='Обнаружена резервная копия вашего теста. Восстановить?'):
                        self.open_file(True, save_path)        
                    else:
                        open(save_path, 'w', encoding='utf-8')

        except Exception:
            pass

    def reserve_copy(self):
        directory = self.get_app_data_dir()
        save_path = os.path.join(directory, 'reserve_copy.json')

        with open(save_path, 'w', encoding='utf-8') as f:
                json.dump(app.questions, f, ensure_ascii=False, indent=4)

if __name__ == '__main__':
    app = Redactor()
    def on_closing():
        if messagebox.askokcancel("Выход", "Вы действительно хотите выйти?"):
            app.destroy()

    app.protocol("WM_DELETE_WINDOW", on_closing)
    app.mainloop()
