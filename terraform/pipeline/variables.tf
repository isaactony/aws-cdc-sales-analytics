variable "project" {
  type    = string
  default = "shop"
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

variable "my_ip" {
  description = "The one address allowed to reach Postgres. The Makefile sets it, and it is never committed"
  type        = string
  sensitive   = true

  validation {
    condition     = can(cidrhost("${var.my_ip}/32", 0)) && var.my_ip != "0.0.0.0"
    error_message = "This must be one IPv4 address, without a mask."
  }
}

variable "password_version" {
  description = "Raise by one to change both database passwords"
  type        = number
  default     = 1
}
