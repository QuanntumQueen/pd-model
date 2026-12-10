resource "yandex_vpc_network" "this" {
  name      = "${var.name}-network"
  folder_id = var.folder_id
  labels    = var.labels
}

# NAT для узлов без публичных IP
resource "yandex_vpc_gateway" "nat" {
  name      = "${var.name}-nat"
  folder_id = var.folder_id
  shared_egress_gateway {}
}

resource "yandex_vpc_route_table" "private" {
  name       = "${var.name}-private"
  folder_id  = var.folder_id
  network_id = yandex_vpc_network.this.id

  static_route {
    destination_prefix = "0.0.0.0/0"
    gateway_id         = yandex_vpc_gateway.nat.id
  }
}

resource "yandex_vpc_subnet" "this" {
  for_each = var.subnets

  name           = "${var.name}-${each.key}"
  folder_id      = var.folder_id
  network_id     = yandex_vpc_network.this.id
  zone           = each.key
  v4_cidr_blocks = [each.value]
  route_table_id = yandex_vpc_route_table.private.id
  labels         = var.labels
}
