variable "project" {
  description = "Prefix for every name"
  type        = string
  default     = "shop"
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "profile" {
  description = "AWS CLI profile. Never the root user"
  type        = string
  default     = "cdc"
}

variable "alert_email" {
  description = "Where budget and pipeline alerts go. Set it in terraform.tfvars, which Git ignores"
  type        = string
  sensitive   = true

  validation {
    condition     = can(regex("^[^@ ]+@[^@ ]+\\.[^@ ]+$", var.alert_email))
    error_message = "This must be an email address."
  }
}

variable "budget_limit" {
  description = "Hard limit for the whole project, in US dollars"
  type        = number
  default     = 10
}

variable "budget_alerts" {
  description = "Send an email when the month's bill passes each of these, in US dollars"
  type        = list(number)
  default     = [3, 5, 8]
}

variable "athena_scan_limit_bytes" {
  description = "Athena stops any query that reads more than this. 500 MB costs about a quarter of a cent"
  type        = number
  default     = 500000000
}
