# Heimdall Student — WinUI 3

Новый Windows-клиент на WinUI 3 и C#. Исходное приложение на PySide6 пока сохранено
рядом, чтобы переход был постепенным и можно было сверять поведение с прежней версией.

## Что уже перенесено

- WinUI 3-оболочка с Fluent-элементами, светлой/тёмной темой и адаптивной компоновкой.
- Ручной ввод адреса и порта сервера, проверка `/api/health`.
- Асинхронный UDP-автопоиск по протоколу существующего backend.
- Вход студента через группу, ФИО и код; bearer-токен хранится только в памяти.
- Выход и явное удаление серверной сессии.
- Загрузка доступных тестов и оценок.
- Начало/продолжение попытки, четыре вида ответов и автосохранение с debounce.
- серверный таймер, опрос статуса попытки, сдача и отображение результата, если он разрешён;
- ограничение времени сетевых операций и отображение сетевых/API-ошибок.

Античит намеренно не включён. До готового релиза осталось проверить приложение сборкой и на
реальном backend и отполировать упаковку/доступность интерфейса.

## Тесты API-ядра

HTTP-клиент и модели вынесены в обычную .NET-библиотеку, чтобы проверять API-контракты без
Windows SDK и UI:

```powershell
dotnet test .\tests\Heimdall.Student.Core.Tests\Heimdall.Student.Core.Tests.csproj
```

## Сборка

Требуются .NET 8 SDK, Windows SDK 10.0.19041 или новее, установленная в Visual Studio
поддержка Windows App SDK C# и доступ к NuGet. Публикацию запускайте из Developer PowerShell
для Visual Studio, чтобы использовались установленные вместе с ней XAML/PRI build tools:

```powershell
Set-Location .\student-app-winui
msbuild .\src\Heimdall.Student\Heimdall.Student.csproj /restore /t:Publish /m /p:Configuration=Release /p:Platform=x64 /p:RuntimeIdentifier=win-x64
dotnet test .\tests\Heimdall.Student.Core.Tests\Heimdall.Student.Core.Tests.csproj
```

Конфигурация сейчас ориентирована на непакетный self-contained `win-x64` запуск, чтобы
соответствовать прежнему сценарию запуска приложения без MSIX-инсталлятора. Готовое приложение
находится в `src\Heimdall.Student\bin\x64\Release\net8.0-windows10.0.19041.0\win-x64\publish`.
