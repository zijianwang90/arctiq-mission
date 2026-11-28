# Databricks notebook source

result = spark.sql("SELECT 1 AS expected_value").collect()
if len(result) != 1 or result[0].expected_value != 1:
    raise RuntimeError(f"Unexpected Spark SQL result: {result}")

dbutils.notebook.exit("Spark SQL returned the expected value: 1")
