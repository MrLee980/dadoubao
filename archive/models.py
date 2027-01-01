import uuid

from django.db import models


class Department(models.Model):
    name = models.CharField(max_length=40, unique=True)


class Registration(models.Model):
    login = models.TextField(unique=True)
    name = models.CharField(max_length=40)
    department = models.CharField(max_length=40)
    password = models.CharField(max_length=255)
    created = models.DateTimeField(auto_now_add=True)


class Employee(models.Model):
    login = models.TextField(unique=True)
    name = models.CharField(max_length=40)
    department = models.ForeignKey(Department, on_delete=models.PROTECT)
    password = models.CharField(max_length=255)
    active = models.BooleanField(default=True)
    admin = models.BooleanField(default=False)
    revision = models.PositiveIntegerField(default=1)
    otp = models.TextField(blank=True)
    last_step = models.BigIntegerField(default=-1)
    temporary = models.BooleanField(default=True)


class Category(models.Model):
    name = models.CharField(max_length=40, unique=True)
    position = models.PositiveIntegerField()

    class Meta:
        ordering = ("position", "id")


class Record(models.Model):
    key = models.UUIDField(default=uuid.uuid4, unique=True)
    name = models.CharField(max_length=200)
    title = models.CharField(max_length=200)
    size = models.BigIntegerField()
    folder = models.ForeignKey(Category, null=True, on_delete=models.PROTECT)
    note = models.CharField(max_length=2000, blank=True)
    owner = models.ForeignKey(Employee, null=True, on_delete=models.SET_NULL)
    author = models.CharField(max_length=40)
    department = models.ForeignKey(Department, on_delete=models.PROTECT)
    departments = models.ManyToManyField(Department, related_name="shared")
    employees = models.ManyToManyField(Employee, related_name="shared")
    everyone = models.BooleanField(default=False)
    downloadable = models.BooleanField(default=False)
    watermark = models.BooleanField(default=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)
    deleted = models.BooleanField(default=False)
    stars = models.ManyToManyField(Employee, related_name="favorites")


class Visit(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE)
    record = models.ForeignKey(Record, on_delete=models.CASCADE)
    time = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("employee", "record")


class Upload(models.Model):
    key = models.UUIDField(default=uuid.uuid4, primary_key=True)
    owner = models.ForeignKey(Employee, on_delete=models.CASCADE)
    name = models.CharField(max_length=200)
    size = models.BigIntegerField()
    hashes = models.JSONField(default=list)
    updated = models.DateTimeField(auto_now=True)


class Audit(models.Model):
    actor = models.TextField()
    action = models.CharField(max_length=50)
    target = models.TextField()
    time = models.DateTimeField(auto_now_add=True, db_index=True)


class Attempt(models.Model):
    login = models.TextField(primary_key=True)
    count = models.IntegerField(default=0)
    start = models.BigIntegerField()


class Work(models.Model):
    folder = models.ForeignKey(Category, null=True, on_delete=models.PROTECT)
    title = models.CharField(max_length=160)
    kind = models.CharField(max_length=8)
    author = models.CharField(max_length=40)
    owner = models.ForeignKey(Employee, null=True, on_delete=models.SET_NULL)
    everyone = models.BooleanField(default=False)
    departments = models.ManyToManyField(Department, related_name="workspaces")
    employees = models.ManyToManyField(Employee, related_name="workspaces")
    body = models.BinaryField(default=bytes)
    epoch = models.PositiveIntegerField(default=1)
    sequence = models.PositiveIntegerField(default=0)
    updated = models.DateTimeField(auto_now=True)


class Version(models.Model):
    work = models.ForeignKey(Work, on_delete=models.CASCADE)
    body = models.BinaryField()
    actor = models.CharField(max_length=40)
    time = models.DateTimeField(auto_now_add=True)
