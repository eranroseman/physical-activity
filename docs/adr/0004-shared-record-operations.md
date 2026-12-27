# Use shared scripts for record operations

Several skills update the same coaching record. The agent could write to the database directly, but each skill might then match imported activities, check an agreement or calculate progress differently. Every skill instead uses shared Python standard library scripts for these operations, which requires Python on the person's computer and permission for the host to run it.
