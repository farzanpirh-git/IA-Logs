resource "aws_sesv2_email_identity" "sender" {
  email_identity = var.ses_sender_email
}

resource "aws_sesv2_email_identity" "sandbox_recipients" {
  for_each = setsubtract(var.ses_sandbox_recipient_emails, toset([var.ses_sender_email]))

  email_identity = each.value
}

locals {
  ses_sender_identity_arn = "arn:${local.partition}:ses:${var.aws_region}:${local.account_id}:identity/${aws_sesv2_email_identity.sender.email_identity}"
}
