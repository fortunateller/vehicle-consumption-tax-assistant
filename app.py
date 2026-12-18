import os
from pathlib import Path
from sqlite3 import Error as SQLiteError
import sys

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication, QMessageBox

from taxdesk.store import Store
from taxdesk.ui import MainWindow, configure


def main():
    app = QApplication(sys.argv)
    configure(app)
    app.setOrganizationName("TaxDesk")
    app.setApplicationName("VehicleConsumptionTax")
    app.setApplicationDisplayName("汽车消费税计算助手")
    folder = Path(os.environ.get("VEHICLE_TAX_DATA_DIR") or QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppLocalDataLocation
    ))
    try:
        folder.mkdir(parents=True, exist_ok=True)
        db = Store(folder / "ledger.sqlite3")
    except (OSError, SQLiteError) as error:
        QMessageBox.critical(None, "无法打开本地台账", str(error))
        return 1
    try:
        window = MainWindow(db)
        window.show()
        return app.exec()
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
