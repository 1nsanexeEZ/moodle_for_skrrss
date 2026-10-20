using Heimdall.Student.ViewModels;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Navigation;
using Windows.System;

namespace Heimdall.Student.Views;

public sealed partial class ServerPage : Page
{
    public ServerPage()
    {
        InitializeComponent();
    }

    public MainViewModel ViewModel { get; private set; } = null!;

    protected override void OnNavigatedTo(NavigationEventArgs e)
    {
        ViewModel = (MainViewModel)e.Parameter;
        if (!string.IsNullOrWhiteSpace(ViewModel.Host))
        {
            HostTextBox.Text = ViewModel.Host;
            PortTextBox.Text = ViewModel.Port;
        }

        base.OnNavigatedTo(e);
    }

    private async void ConnectButton_Click(object sender, RoutedEventArgs e)
    {
        await ViewModel.ConnectAsync(HostTextBox.Text, PortTextBox.Text);
    }

    private async void DiscoverButton_Click(object sender, RoutedEventArgs e)
    {
        await ViewModel.DiscoverServerAsync();
        if (!string.IsNullOrWhiteSpace(ViewModel.Host))
        {
            HostTextBox.Text = ViewModel.Host;
            PortTextBox.Text = ViewModel.Port;
        }
    }

    private async void Field_KeyDown(object sender, KeyRoutedEventArgs e)
    {
        if (e.Key == VirtualKey.Enter && ViewModel.IsIdle)
        {
            e.Handled = true;
            await ViewModel.ConnectAsync(HostTextBox.Text, PortTextBox.Text);
        }
    }
}
