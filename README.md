# PoolSports Reservations — Staff Manual

Welcome to the PoolSports reservation system. This manual explains the daily operational workflow chronologically, from opening the shift to managing live tables.

> [!IMPORTANT]
> **Environment:** Runs locally on the venue's computers via the local WiFi network.

---

## 🔑 1. User Roles & Login

Your access depends on your PIN.

* **Staff (Mitarbeiter):** Can make reservations via Quick Check, view the Calendar, seat walk-ins, and free tables. Staff see the **Agenda** (read-only list of today's bookings).
* **Admin (Schichtleitung):** Complete control. Can start the shift, assign tables via the **Wartend Panel**, lock tables ("Defekt" / "Repariert"), upload CSV backups, and send assigned reservations back to Wartend.

---

## 🔄 2. The Complete Reservation Workflow

Below is the lifecycle of a reservation, from the moment the phone rings to the moment the guest is assigned a table.

```mermaid
flowchart TD
    A["📞 1. Guest Calls"] --> B["📅 2. Check Calendar"]
    B --> C{"Is the day busy?"}
    C -- "Yes" --> D["⚡ 3. Use Quick Check"]
    C -- "No" --> E["💾 4. Create Booking"]
    D --> E
    E --> F["🌅 5. Shift Starts (Neuer Tag)"]
    F --> G["⏳ 6. Sent to Wartend Panel"]
    G --> H["🎱 7. Admin Assigns Table"]

    style A fill:#2d3748,stroke:#f6e05e,color:#fff
    style B fill:#2d3748,stroke:#63b3ed,color:#fff
    style C fill:#4a5568,stroke:#a0aec0,color:#fff
    style D fill:#2d3748,stroke:#fbd38d,color:#fff
    style E fill:#2d3748,stroke:#68d391,color:#fff
    style F fill:#2d3748,stroke:#b794f4,color:#fff
    style G fill:#2d3748,stroke:#f6ad55,color:#fff
    style H fill:#2d3748,stroke:#fc8181,color:#fff
```

---

## 📞 3. Taking Reservations (Quick Check)

When a guest calls, use **Verfügbarkeit prüfen** (Quick Check) to check capacity.

1. **Enter Details:** Select Date, Start/End Time (or Open End), Game Type, Table Count, and Floor.
2. **Check:** Click "Verfügbarkeit prüfen".
3. **Available (Green):** Enter Name, Phone, People, and Notes. Click "Reservierung erstellen".
4. **Not Available (Red):** The system warns "Keine ausreichende Kapazität". Click one of the suggested **"Nächste freie Zeiten"** to jump to a free slot.

> [!NOTE]
> **Multiple Floors:** If you select multiple floors for a single booking, the reservation is not assigned to a specific floor. By default, unassigned reservations are placed on the **EG** floor.

---

## 📅 4. Reviewing the Calendar

The Calendar provides a visual overview of all upcoming bookings on a daily basis.

* **Viewing:** Click on any date to open the Daily Panel and view the list of reservations for that day.
* **Overbooking Warnings:** The system **does not** physically block you from placing an overlapping reservation on the same table. If an overlap occurs, the system will highlight the error with an orange warning border. Do not ignore these warnings.

---

## 🎱 5. Live Dashboard (Running the Shift)

The Live Dashboard is where you manage real-time table statuses. 

### Views
* **🗺️ Floor Plan (Visual):** Shows the physical layout of the tables.
* **📋 List View (Tabellenansicht):** A vertical table list with advanced filters (Game Type, Status, Floor, Open End). 
  * **Database Recovery (Admin):** This screen is also where Admins can **upload a CSV file** to restore the system if the database becomes corrupted.

### The Side Panels
* **Agenda (Staff):** A read-only list showing all reservations happening today.
* **Wartend Panel (Admin):** Shows incoming reservations that have not been assigned a specific table. Admins can drag and drop these to physical tables and filter the list by Floor and Game Type.

### Table Status Colors

| Icon | Status | Meaning |
| :---: | :--- | :--- |
| 🟢 | **Frei (Green)** | Completely free. |
| 🟡 | **Reserviert (Yellow)** | Booked for an upcoming guest. |
| 🔴 | **Belegt (Red)** | Currently occupied (Timer starts). |
| 🔵 | **Belegt + Res. (Blue)** | Occupied, but a reservation is coming up next. |
| ⚫ | **Defekt (Grey)** | Broken (Admin only). |

### Seating Actions
Click any table to open its control window:
- **Walk-In 👥:** (Green table) Seat a guest instantly.
- **Walk-In vergeben bis [Time]:** (Yellow table) Seat a walk-in guest *only* until the reserved time.
- **Belegt ✅:** Seat a reserved guest. The timer begins immediately.
- **Tisch freigeben:** Clear the table when a guest pays.
- **No-Show ❌:** Cancel a missing reservation.
- **Undo ↩:** Revert an accidental click.
- **Zurück zu Wartend:** (Admin only) Send an assigned reservation back to the Wartend list.

---

## 🚨 6. Troubleshooting

* **Start.bat Window:** Do not close the black `start.bat` window on the main PC. If the dashboard freezes or goes offline, check the main PC, double-click `start.bat` if closed, and refresh your tablet.
