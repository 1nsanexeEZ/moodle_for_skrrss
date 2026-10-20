using Heimdall.Student.ViewModels;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Navigation;

namespace Heimdall.Student.Views;

public sealed partial class DashboardPage : Page
{
    public DashboardPage()
    {
        InitializeComponent();
    }

    public MainViewModel ViewModel { get; private set; } = null!;

    protected override void OnNavigatedTo(NavigationEventArgs e)
    {
        ViewModel = (MainViewModel)e.Parameter;
        base.OnNavigatedTo(e);
    }

    private async void RefreshButton_Click(object sender, RoutedEventArgs e)
    {
        await ViewModel.RefreshDashboardAsync();
    }

    private async void LogoutButton_Click(object sender, RoutedEventArgs e)
    {
        await ViewModel.LogoutAsync();
    }

    private async void StartTestButton_Click(object sender, RoutedEventArgs e)
    {
        if (sender is not Button { Tag: not null } button ||
            !int.TryParse(button.Tag.ToString(), out var sessionId))
        {
            return;
        }

        await ViewModel.StartAttemptAsync(sessionId);
    }
}
