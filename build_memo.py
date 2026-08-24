from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch
import json

with open("evidence/risk-pipeline-output.json") as f:
    data = json.load(f)

portfolio = data["portfolio"]
sens = data["sensitivity"]

doc = SimpleDocTemplate("investment-memo.pdf", pagesize=letter,
                         topMargin=0.75*inch, bottomMargin=0.75*inch,
                         leftMargin=0.75*inch, rightMargin=0.75*inch)
styles = getSampleStyleSheet()
title_style = styles["Title"]
h2 = ParagraphStyle("H2", parent=styles["Heading2"], spaceBefore=14, spaceAfter=6)
body = ParagraphStyle("Body", parent=styles["Normal"], spaceAfter=8, leading=14)
small = ParagraphStyle("Small", parent=styles["Normal"], fontSize=9, leading=12, textColor=colors.grey)

story = []
story.append(Paragraph("Investment Memo: Q3 Security Remediation Budget", title_style))
story.append(Paragraph(
    "Prepared for: Executive leadership &nbsp;|&nbsp; Budget: $45,000 &nbsp;|&nbsp; "
    "Prepared by: GRC Analyst (UBI-2026-0040)", small))
story.append(Spacer(1, 12))

story.append(Paragraph("Recommendation", h2))
story.append(Paragraph(
    "Fund three remediations at a total cost of $20,400 -- less than half the available "
    "$45,000 budget. Modeled residual-risk reduction: approximately $205 million in expected "
    "annual loss, dominated by two very large customer/backup data stores where the underlying "
    "record counts alone put inherent risk in the hundreds of millions of dollars. This "
    "recommendation held up under a stress test: re-running the entire analysis with loss "
    "estimates deliberately shifted 10% higher and 10% lower left the same three items as the "
    "clear best use of the budget both times.", body))

story.append(Paragraph("What we're funding", h2))
funded = [
    ("Finding", "Asset", "Issue", "Cost"),
    ("VF-004", "files-01", "SMB signing not required on the primary file/attachment store (920,000 records)", "$7,620"),
    ("VF-006", "backup-01", "Backup management interface reachable from the general user network (920,000 records)", "$8,220"),
    ("VF-011", "db-reporting", "TLS certificate on the reporting database expires in 12 days", "$4,560"),
]
t = Table(funded, colWidths=[0.7*inch, 0.9*inch, 3.4*inch, 0.7*inch])
t.setStyle(TableStyle([
    ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#1a2744")),
    ("TEXTCOLOR", (0,0), (-1,0), colors.white),
    ("FONTSIZE", (0,0), (-1,-1), 9),
    ("GRID", (0,0), (-1,-1), 0.5, colors.grey),
    ("VALIGN", (0,0), (-1,-1), "TOP"),
    ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f2f4f8")]),
]))
story.append(t)
story.append(Spacer(1, 10))
story.append(Paragraph(
    "VF-004 and VF-006 dominate this decision by sheer scale: both sit on assets holding "
    "roughly 920,000 records each, which alone accounts for the size of the modeled loss "
    "figures. VF-011 is a smaller but time-boxed risk -- the certificate expires in under two "
    "weeks regardless of anything else we decide here.", body))

story.append(Paragraph("Why not something else", h2))
story.append(Paragraph(
    "The remaining budget ($24,600) was genuinely available to fund a fourth or fifth item, but "
    "the model requires exactly three treatments, optimizing total risk reduction under budget. "
    "Every other finding was individually smaller in modeled impact than the three funded here, "
    "by a wide enough margin that no combination including a fourth swap would have beaten this "
    "portfolio. The eight deferred findings are not being ignored -- each has an explicit "
    "review trigger in risk-register.csv (mostly: revisit at the next budget cycle, or sooner if "
    "the asset's criticality or exposure changes) -- deferred means \"not the best use of this "
    "specific budget this cycle,\" not \"accepted as fine.\"", body))

story.append(Paragraph("A flagged finding we are NOT funding", h2))
story.append(Paragraph(
    "VF-003 (an outdated VPN appliance, high criticality, $3.1M revenue dependency) looks like it "
    "should be an obvious priority: CVSS 8.8, existing compensating controls (MFA, geo-alerting) "
    "notwithstanding. We are deliberately not funding it this cycle. The scanner's evidence for "
    "this specific finding is a version-banner match only -- no functional test confirmed the "
    "vulnerability is actually present on this asset, unlike every other finding in this scan, "
    "which carries validated or configuration-confirmed evidence. Version-banner detection is a "
    "well-known source of false positives (a vendor can backport a security fix without changing "
    "the reported version string). Recommendation: request a functional re-scan or manual "
    "verification before committing budget here, not because the finding is unimportant if real, "
    "but because spending against unconfirmed evidence is how budget gets wasted on findings that "
    "turn out not to exist.", body))

story.append(Paragraph("Confidence and what would change this decision", h2))
story.append(Paragraph(
    "This recommendation is stable under a 10% swing in our loss estimates in either direction -- "
    "the same three items remain optimal. It would change if: (1) VF-003's evidence is upgraded "
    "from version-match to functional confirmation, which could make it competitive for a future "
    "cycle's budget; (2) any deferred finding's asset criticality or record count materially "
    "increases; or (3) the budget itself changes significantly -- at roughly double the current "
    "budget, several of the deferred items would likely become fundable without displacing the "
    "three recommended here.", body))

story.append(Spacer(1, 14))
story.append(Paragraph(
    "Full methodology, every formula and constant used, and the two alternatives considered and "
    "rejected for the false-positive call are documented in decision-log.md (D-004 through D-008) "
    "and evidence-index.csv (C-006 through C-009).", small))

doc.build(story)
print("wrote investment-memo.pdf")
