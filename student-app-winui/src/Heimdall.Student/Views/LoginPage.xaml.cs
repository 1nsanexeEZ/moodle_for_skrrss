using Heimdall.Student.ViewModels;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Navigation;
using Windows.System;

namespace Heimdall.Student.Views;

public sealed partial class LoginPage : Page
{
    public LoginPage()
    {
        InitializeComponent();
        Loaded += (_, _) => GroupTextBox.Focus(FocusState.Programmatic);
    }

    public MainViewModel ViewModel { get; private set; } = null!;

    protected override void OnNavigatedTo(NavigationEventArgs e)
    {
        ViewModel = (MainViewModel)e.Parameter;
        base.OnNavigatedTo(e);
    }

    private async Task LoginAsync()
    {
        await ViewModel.LoginAsync(
            GroupTextBox.Text,
            NameTextBox.Text,
            CodePasswordBox.Password);
        if (ViewModel.IsAuthenticated)
        {
            CodePasswordBox.Password = string.Empty;
        }
    }

    private async void LoginButton_Click(object sender, RoutedEventArgs e)
    {
        await LoginAsync();
    }

    private async void Field_KeyDown(object sender, KeyRoutedEventArgs e)
    {
        if (e.Key == VirtualKey.Enter && ViewModel.IsIdle)
        {
            e.Handled = true;
            await LoginAsync();
        }
    }

    private void ChangeServerButton_Click(object sender, RoutedEventArgs e)
    {
        ViewModel.ChangeServer();
    }
}
