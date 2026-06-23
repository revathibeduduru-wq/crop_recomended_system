import React from "react";
import useLiveData from "../hooks/useLiveData";
import StatusCard  from "./StatusCard";
import Charts from "./Charts";
import AlertBox from "./AlertBox";

function Dashboard() {
  const { data, alert } = useLiveData();

  if (!data) return <h2>Loading...</h2>;

  return (
    <div className="dashboard">
      <h1>🌱 AgroGuard AI Dashboard</h1>

      <div className="cards">
        <StatusCard
          title="Temperature"
          value={data.temperature}
          unit="°C"
        />
        <StatusCard
          title="Humidity"
          value={data.humidity}
          unit="%"
        />
        <StatusCard
          title="Soil Moisture"
          value={data.soil_moisture}
          unit="%"
        />
        <StatusCard
          title="Crop Stress Index"
          value={data.csi}
          unit=""
        />
      </div>

      <Charts data={data} />

      <AlertBox message={alert} />
    </div>
  );
}

export default Dashboard;

