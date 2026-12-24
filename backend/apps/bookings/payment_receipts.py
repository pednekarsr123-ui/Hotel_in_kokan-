from decimal import Decimal, InvalidOperation
from html import escape
from io import BytesIO

from django.http import HttpResponse
from django.shortcuts import get_object_or_404

from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from apps.waterpark.permissions import is_waterpark_manager

from .models import Payment, PaymentReceipt


def format_money(value):
    try:
        return f"INR {Decimal(str(value or '0')):,.2f}"
    except (InvalidOperation, ValueError, TypeError):
        return "INR 0.00"


class PaymentReceiptPDFView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, payment_id):
        payment = get_object_or_404(
            Payment.objects.select_related(
                "booking",
                "booking__hotel",
                "booking__room",
                "waterpark_booking",
                "waterpark_booking__package",
                "waterpark_booking__slot",
                "hall_booking",
                "hall_booking__hall",
                "hall_booking__hall__hotel",
                "hall_booking__slot",
                "user",
            ),
            pk=payment_id
        )

        user = request.user

        is_admin = user.is_staff or user.is_superuser
        is_customer = payment.user_id == user.id
        is_hotel_owner = bool(
            payment.booking_id
            and payment.booking.hotel.owner_id == user.id
        )
        is_waterpark_manager_user = bool(
            payment.waterpark_booking_id and is_waterpark_manager(user)
        )
        is_hall_owner = bool(
            payment.hall_booking_id
            and payment.hall_booking.hall.hotel.owner_id == user.id
        )

        if not (is_admin or is_customer or is_hotel_owner or is_waterpark_manager_user or is_hall_owner):
            raise NotFound("Receipt not found.")

        receipt = PaymentReceipt.objects.filter(
            payment=payment
        ).first()

        if receipt is None or payment.status not in ("captured", "refunded"):
            raise NotFound("A verified payment receipt is not available.")

        pdf_buffer = BytesIO()
        self.generate_pdf(receipt, pdf_buffer)

        response = HttpResponse(
            pdf_buffer.getvalue(),
            content_type="application/pdf"
        )

        response["Content-Disposition"] = (
            f'attachment; filename="{receipt.receipt_number}.pdf"'
        )

        response["X-Content-Type-Options"] = "nosniff"

        return response

    def generate_pdf(self, receipt, output):
        data = receipt.snapshot

        document = SimpleDocTemplate(
            output,
            pagesize=A4,
            rightMargin=18 * mm,
            leftMargin=18 * mm,
            topMargin=18 * mm,
            bottomMargin=18 * mm,
        )

        styles = getSampleStyleSheet()

        title_style = ParagraphStyle(
            "ReceiptTitle",
            parent=styles["Title"],
            alignment=TA_CENTER,
            fontSize=20,
            spaceAfter=8,
        )

        subtitle_style = ParagraphStyle(
            "ReceiptSubtitle",
            parent=styles["Normal"],
            alignment=TA_CENTER,
            fontSize=10,
            textColor=colors.grey,
        )

        section_style = ParagraphStyle(
            "ReceiptSection",
            parent=styles["Heading2"],
            fontSize=12,
            spaceBefore=12,
            spaceAfter=7,
        )

        normal_style = styles["Normal"]

        def safe(value):
            return escape(str(value if value is not None else ""))

        def money(value):
            return format_money(value)

        story = []

        story.append(Paragraph("HOTEL IN KONKAN", title_style))
        story.append(Paragraph("PAYMENT RECEIPT", subtitle_style))
        story.append(Spacer(1, 16))

        story.append(Paragraph(
            f"<b>Receipt Number:</b> {safe(receipt.receipt_number)}",
            normal_style
        ))

        story.append(Paragraph(
            f"<b>Issued At:</b> {safe(receipt.issued_at.strftime('%d %B %Y, %I:%M %p'))}",
            normal_style
        ))

        story.append(Spacer(1, 12))
        story.append(Paragraph("Customer Details", section_style))

        customer_rows = [
            ["Customer", safe(data.get("customer_name"))],
            ["Email", safe(data.get("customer_email"))],
        ]

        customer_table = Table(
            customer_rows,
            colWidths=[42 * mm, 125 * mm]
        )

        customer_table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
            ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ]))

        story.append(customer_table)

        story.append(Paragraph("Booking Details", section_style))

        if data.get("booking_type") == "wedding_hall":
            booking_rows = [
                ["Hall Booking ID", safe(data.get("hall_booking_id"))],
                ["Hotel", safe(data.get("hotel_name"))],
                ["Venue", safe(data.get("hall_name"))],
                ["Address", safe(data.get("hall_address"))],
                ["Event", safe(data.get("event_type"))],
                ["Guests", safe(data.get("expected_guests"))],
                ["Date", safe(data.get("visit_date"))],
                ["Time", f"{safe(data.get('slot_start'))} - {safe(data.get('slot_end'))}"],
            ]
            amount_rows = [
                ["Approved Booking Amount", money(data.get("approved_amount"))],
                ["Amount Paid", money(data.get("amount_paid"))],
            ]
        elif data.get("booking_type") == "waterpark":
            booking_rows = [
                ["Booking Reference", safe(data.get("waterpark_booking_reference"))],
                ["Experience", safe(data.get("package_name"))],
                ["Visit Date", safe(data.get("visit_date"))],
                ["Time Slot", f"{safe(data.get('slot_start'))} - {safe(data.get('slot_end'))}"],
                ["Tickets", safe(data.get("ticket_count"))],
                ["Price per Ticket", money(data.get("unit_price"))],
            ]
            amount_rows = [
                ["Booking Total", money(data.get("booking_total"))],
                ["Amount Paid", money(data.get("amount_paid"))],
            ]
        else:
            booking_rows = [
                ["Booking ID", safe(data.get("booking_id"))],
                ["Hotel", safe(data.get("hotel_name"))],
                ["Location", safe(data.get("hotel_location"))],
                ["Room", safe(data.get("room_name"))],
                ["Check-in", safe(data.get("check_in"))],
                ["Check-out", safe(data.get("check_out"))],
                ["Guests", safe(data.get("guests"))],
                ["Rooms", safe(data.get("room_count"))],
            ]
            amount_rows = [
                ["Booking Total", money(data.get("booking_total"))],
                ["Advance Amount", money(data.get("advance_amount"))],
                ["Balance Amount", money(data.get("balance_amount"))],
            ]

        booking_table = Table(
            booking_rows,
            colWidths=[42 * mm, 125 * mm]
        )

        booking_table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
            ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ]))

        story.append(booking_table)

        story.append(Paragraph("Payment Details", section_style))

        payment_rows = [
            ["Payment Record ID", safe(data.get("payment_id"))],
            ["Provider", safe(data.get("provider"))],
            ["Provider Order ID", safe(data.get("provider_order_id"))],
            ["Provider Payment ID", safe(data.get("provider_payment_id"))],
            ["Payment Method", safe(data.get("payment_method"))],
            ["Payment Date", safe(data.get("paid_at"))],
            ["Payment Status", safe(data.get("payment_status"))],
            ["Amount Paid", money(data.get("amount_paid"))],
            ["Currency", safe(data.get("currency"))],
        ]

        payment_table = Table(
            payment_rows,
            colWidths=[42 * mm, 125 * mm]
        )

        payment_table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
            ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ]))

        story.append(payment_table)

        story.append(Paragraph("Booking Amount Summary", section_style))

        amount_table = Table(
            amount_rows,
            colWidths=[42 * mm, 125 * mm]
        )

        amount_table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
            ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ]))

        story.append(amount_table)
        story.append(Spacer(1, 18))

        story.append(Paragraph(
            "This document confirms the payment recorded by Hotel in Konkan. "
            "It is generated from the saved booking and verified payment "
            "records. Any remaining hotel booking balance shown above is "
            "informational and is not an additional payment collected by this receipt.",
            styles["Italic"]
        ))

        story.append(Spacer(1, 8))

        story.append(Paragraph(
            "This is a computer-generated receipt.",
            subtitle_style
        ))

        document.build(story)
