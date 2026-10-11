import PyInstaller.__main__
import os
import shutil

def build():
    print("=" * 50)
    print("Сборка Easy2 Testing System")
    print("=" * 50)
    
    # Очистка старых файлов
    if os.path.exists("build"):
        shutil.rmtree("build")
        print("Очищена папка build")
    
    if os.path.exists("dist"):
        shutil.rmtree("dist")
        print("Очищена папка dist")
    
    # Аргументы для PyInstaller
    args = [
        'server.spec',
        '--clean',
        '--noconfirm',
    ]
    
    # Запуск сборки
    print("Запуск сборки...")
    PyInstaller.__main__.run(args)
    
    # Проверка результата
    exe_path = "dist/Easy2_Server.exe"
    if os.path.exists(exe_path):
        size = os.path.getsize(exe_path) / (1024*1024)
        print(f"\n✓ Сборка успешна!")
        print(f"Файл: {exe_path}")
        print(f"Размер: {size:.2f} MB")
        print("\nВАЖНО: При запуске .exe файла не закрывайте консольное окно!")
        print("Оно содержит работающий Flask сервер.")
    else:
        print("\n✗ Ошибка сборки!")

if __name__ == "__main__":
    build()
    input("\nНажмите Enter для выхода...")