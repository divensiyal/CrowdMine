import "./DataComponents.css";

function formatCell(value) {
  if (value === null || value === undefined || value === "") {
    return null;
  }

  if (typeof value === "boolean") {
    return value ? "true" : "false";
  }

  return String(value);
}

function DataTable({ columns, rows, emptyMessage = "No rows to show." }) {
  if (!rows || rows.length === 0) {
    return <p className="cm-muted">{emptyMessage}</p>;
  }

  const headers =
    columns && columns.length > 0 ? columns : Object.keys(rows[0]);

  return (
    <div className="cm-table-wrap cm-table--scroll">
      <table className="cm-table">
        <thead>
          <tr>
            <th>#</th>
            {headers.map((column) => (
              <th key={column}>{column}</th>
            ))}
          </tr>
        </thead>

        <tbody>
          {rows.map((row, index) => (
            <tr key={index}>
              <td className="cm-muted">{index + 1}</td>

              {headers.map((column) => {
                const value = formatCell(row[column]);

                return (
                  <td
                    key={column}
                    className={
                      value === null ? "cm-table__empty-cell" : undefined
                    }
                  >
                    {value === null ? "empty" : value}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default DataTable;
