from Controller.main_controller import MainController
from Controller.settings import Settings
from View.main_window import MainWindow


def main():
    settings = Settings()
    window = MainWindow(settings.get("appearance_mode"))
    MainController(window, settings)
    window.mainloop()


if __name__ == "__main__":
    main()
