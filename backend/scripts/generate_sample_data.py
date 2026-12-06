"""Generate the sample knowledge-base PDFs for the two demo organizations.

    python scripts/generate_sample_data.py            # writes ../sample_data/organization_{a,b}/*.pdf

Organization A: Greenfield University (scholarships, student handbook)
Organization B: Nimbus Technologies (HR: leave, remote work, travel & expenses)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from simple_pdf import build_pdf  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "sample_data"

ORGANIZATION_A = {
    "Scholarship_Rules.pdf": [
        ["# Greenfield University - Scholarship Rules 2026-27",
         "# 1. Overview",
         "Greenfield University offers three scholarships to undergraduate students: the Merit Scholarship, "
         "the Need-Based Scholarship and the Sports Scholarship.",
         "Scholarship amounts are adjusted against tuition fees at the start of each semester.",
         "Applications open on 1 July and close on 31 July every academic year. Late applications are not accepted.",
         "The Scholarship Committee, chaired by the Dean of Students, takes all final decisions."],
        ["# 2. Merit Scholarship",
         "The Merit Scholarship rewards academic excellence. Award: a 50% waiver of tuition fees for the academic year.",
         "Eligibility conditions for the Merit Scholarship:",
         "- The student must be in Year 2 or above.",
         "- The student must have a minimum CGPA of 8.0.",
         "- The Merit Scholarship cannot be combined with any other scholarship. Students who already receive "
         "another scholarship are not eligible.",
         "- The student must have a minimum attendance of 75% in the previous academic year.",
         "The Merit Scholarship is renewed each year only if the student continues to meet all conditions."],
        ["# 3. Need-Based Scholarship",
         "The Need-Based Scholarship supports students from lower-income families. "
         "Award: INR 40,000 per academic year.",
         "Eligibility conditions for the Need-Based Scholarship:",
         "- Annual family income must not exceed INR 600,000.",
         "- The student must have a minimum CGPA of 6.5.",
         "- Open to students in Year 1 or above.",
         "An income certificate issued within the last 12 months must be submitted with the application.",
         "The Need-Based Scholarship may be held together with the Sports Scholarship."],
        ["# 4. Sports Scholarship",
         "The Sports Scholarship supports students who represent the university in competitive sport. "
         "Award: INR 25,000 per academic year and free access to the training facilities.",
         "Eligibility conditions for the Sports Scholarship:",
         "- The student must have represented the university or their state in an inter-university or "
         "state-level competition in the last two years.",
         "- The student must have a minimum CGPA of 6.0."],
        ["# 5. Application Procedure",
         "Step 1: Log in to the Greenfield student portal and open the Scholarships section.",
         "Step 2: Choose the scholarship and fill in the application form.",
         "Step 3: Upload your latest transcript. Add an income certificate for the Need-Based Scholarship, or "
         "competition certificates for the Sports Scholarship.",
         "Step 4: Submit the application before 31 July.",
         "Results are announced by 31 August. Questions can be sent to scholarships@greenfield.edu."],
    ],
    "Student_Handbook.pdf": [
        ["# Greenfield University - Student Handbook",
         "# 1. Tuition Fees and Payment",
         "Tuition for undergraduate programmes is INR 1,20,000 per semester.",
         "Fees for the odd semester are due by 15 August and fees for the even semester are due by 15 January.",
         "A late fee of INR 500 per day is charged after the due date.",
         "Fees can be paid online through the student portal or by bank transfer."],
        ["# 2. Attendance and Examinations",
         "Students must maintain at least 75% attendance in every course to sit the end-semester examination.",
         "End-semester examinations are held in December and May.",
         "A student who misses an examination for medical reasons may apply for a make-up examination within "
         "7 days, with a medical certificate.",
         "Results are published on the student portal within 30 days of the last examination."],
        ["# 3. Library",
         "The Central Library is open from 8:00 AM to 10:00 PM, Monday to Saturday, and from 10:00 AM to 6:00 PM "
         "on Sunday.",
         "Students may borrow up to 4 books at a time for 14 days.",
         "A fine of INR 10 per day is charged for each overdue book."],
        ["# 4. Grievance Procedure",
         "Step 1: Raise the grievance with your course coordinator in writing.",
         "Step 2: If it is not resolved within 7 working days, escalate it to the Head of Department.",
         "Step 3: Unresolved grievances can be submitted to the Student Grievance Cell at grievance@greenfield.edu, "
         "which responds within 15 working days."],
    ],
}

ORGANIZATION_B = {
    "Leave_Policy.pdf": [
        ["# Nimbus Technologies - Leave Policy (effective 1 January 2026)",
         "# 1. Annual Leave",
         "Full-time employees receive 24 days of paid annual leave per calendar year, accrued at 2 days per month.",
         "Part-time employees receive annual leave on a pro-rata basis.",
         "Up to 8 unused days of annual leave may be carried forward to the next calendar year. "
         "Any remaining days lapse on 31 December.",
         "Annual leave of more than 5 consecutive working days must be requested at least 2 weeks in advance."],
        ["# 2. Sick Leave",
         "All employees receive 12 days of paid sick leave per calendar year.",
         "A medical certificate is required for sick leave longer than 2 consecutive days.",
         "Unused sick leave cannot be carried forward and is not paid out."],
        ["# 3. Parental Leave",
         "Parental Leave allows employees to care for a newborn or newly adopted child.",
         "Eligibility conditions for Parental Leave:",
         "- The employee must have completed at least 6 months of continuous service.",
         "- Parental Leave is available to full-time employees only.",
         "- A maximum of 26 weeks may be taken, starting within 12 months of the birth or adoption.",
         "The first 16 weeks are paid at full salary; any remaining weeks are unpaid."],
        ["# 4. How to Apply for Leave",
         "Step 1: Submit the request in the PeopleHub HR portal under Leave > New Request.",
         "Step 2: Your line manager approves or rejects the request within 3 working days.",
         "Step 3: For Parental Leave, also upload a birth or adoption certificate and notify HR at "
         "hr@nimbustech.com at least 8 weeks before the leave starts.",
         "Approved leave appears automatically in the team calendar."],
    ],
    "Remote_Work_Policy.pdf": [
        ["# Nimbus Technologies - Remote Work Policy",
         "# 1. Purpose",
         "This policy explains when employees may work remotely and how to request it.",
         "# 2. Eligibility for Remote Work",
         "An employee may work remotely if all of the following conditions are met:",
         "- The employee must have completed at least 3 months of service (the probation period).",
         "- The employee must have a most recent performance rating of at least 3 on the 5-point scale.",
         "- Employees may work remotely up to 3 days per week. At least 2 days per week are spent in the office.",
         "Roles designated as on-site, such as facilities and lab operations, are not eligible."],
        ["# 3. Requesting Remote Work",
         "Step 1: Discuss the arrangement with your line manager.",
         "Step 2: Submit a Remote Work Request in PeopleHub stating the days you will work remotely.",
         "Step 3: HR confirms the arrangement within 5 working days.",
         "# 4. Equipment and Expenses",
         "Employees approved for remote work receive a one-time home-office allowance of INR 15,000.",
         "Internet costs are reimbursed up to INR 1,000 per month."],
    ],
    "Travel_Expense_Policy.pdf": [
        ["# Nimbus Technologies - Travel and Expense Policy",
         "# 1. Travel Booking",
         "All business travel must be approved by the line manager before booking.",
         "Flights must be booked in economy class. Business class is allowed only for international flights "
         "longer than 8 hours, with Director approval.",
         "Hotels are capped at INR 6,000 per night in metro cities and INR 4,000 per night elsewhere."],
        ["# 2. Per Diem",
         "Employees travelling on business receive a daily allowance (per diem) for meals and local transport.",
         "The per diem is INR 3,000 per day for domestic travel and USD 75 per day for international travel.",
         "No per diem is paid for travel of less than 6 hours.",
         "# 3. Expense Claims",
         "Expense claims must be submitted in PeopleHub within 30 days of returning from the trip.",
         "Original receipts are required for every expense above INR 500.",
         "Claims are reimbursed with the next monthly salary."],
    ],
}

ORGANIZATIONS = {
    "organization_a": ("Greenfield University", ORGANIZATION_A),
    "organization_b": ("Nimbus Technologies", ORGANIZATION_B),
}


def write_all(out_dir: Path = OUT_DIR) -> list[Path]:
    written = []
    for folder, (_, documents) in ORGANIZATIONS.items():
        target = out_dir / folder
        target.mkdir(parents=True, exist_ok=True)
        for filename, pages in documents.items():
            path = target / filename
            path.write_bytes(build_pdf(pages, title=filename.removesuffix(".pdf").replace("_", " ")))
            written.append(path)
    return written


if __name__ == "__main__":
    for p in write_all():
        print(f"wrote {p.relative_to(REPO_ROOT)}")
